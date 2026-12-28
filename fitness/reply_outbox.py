"""Short-lived pending replies, so a provider retry can deliver what failed to send.

Holds only the outgoing text, keyed by message-id hash; never the sender or the
incoming text. Rows are deleted once sent, after MAX_ATTEMPTS or after TTL.
Delivery is at-least-once: a timeout after Meta accepted can repeat a reply.
"""
import time
from fitness.whatsapp_coach import digest

TTL=23*3600
MAX_ATTEMPTS=8

class ReplyOutbox:
    def __init__(self,service):
        self.service=service
        with service.connection() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS coach_reply_outbox(
                id_hash TEXT PRIMARY KEY,reply TEXT NOT NULL,
                created INTEGER NOT NULL,attempts INTEGER NOT NULL DEFAULT 0)""")
            c.execute("DELETE FROM coach_reply_outbox WHERE created<? OR attempts>=?",(int(time.time())-TTL,MAX_ATTEMPTS))
    def pending(self,message_id):
        with self.service.connection() as c:
            row=c.execute("SELECT reply FROM coach_reply_outbox WHERE id_hash=?",(digest(message_id),)).fetchone()
        return row["reply"] if row else None
    def save(self,message_id,reply):
        with self.service.connection() as c:
            c.execute("""INSERT INTO coach_reply_outbox(id_hash,reply,created) VALUES(?,?,?)
                ON CONFLICT(id_hash) DO UPDATE SET reply=excluded.reply""",(digest(message_id),reply,int(time.time())))
    def deliver(self,message_id,reply,send):
        key=digest(message_id)
        with self.service.connection() as c:
            c.execute("UPDATE coach_reply_outbox SET attempts=attempts+1 WHERE id_hash=?",(key,))
        send(reply)
        with self.service.connection() as c:
            c.execute("DELETE FROM coach_reply_outbox WHERE id_hash=?",(key,))
