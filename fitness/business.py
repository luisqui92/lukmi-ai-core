"""Fitness pilot domain service. No external payment or membership activation."""
import sqlite3, secrets, re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

class BusinessError(ValueError): pass

def now(): return datetime.now(timezone.utc).isoformat()

class FitnessBusiness:
    def __init__(self, db):
        self.db = Path(db)
        with self.connection() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS bank_qr(id INTEGER PRIMARY KEY CHECK(id=1),png BLOB NOT NULL,beneficiary TEXT NOT NULL,updated TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS reception_info(id INTEGER PRIMARY KEY CHECK(id=1),name TEXT NOT NULL,hours TEXT NOT NULL,location TEXT NOT NULL,services TEXT NOT NULL,requirements TEXT NOT NULL,payment TEXT NOT NULL,updated TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY, name TEXT NOT NULL, amount_minor INTEGER NOT NULL CHECK(amount_minor>0), active INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS drafts(id TEXT PRIMARY KEY, plan TEXT NOT NULL REFERENCES plans(id), amount_minor INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'draft', created TEXT NOT NULL, updated TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS payment_requests(id TEXT PRIMARY KEY, draft TEXT NOT NULL UNIQUE REFERENCES drafts(id), amount_minor INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'not_connected', created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS benefits(id TEXT PRIMARY KEY, title TEXT NOT NULL, terms TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
            CREATE TABLE IF NOT EXISTS coupons(code TEXT PRIMARY KEY, benefit TEXT NOT NULL REFERENCES benefits(id), created TEXT NOT NULL, redeemed TEXT);
            CREATE TABLE IF NOT EXISTS attendance_requests(id TEXT PRIMARY KEY, reference TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending_verification', created TEXT NOT NULL);
            """)
    @contextmanager
    def connection(self):
        c=sqlite3.connect(self.db, timeout=5)
        c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        try:
            with c: yield c
        finally: c.close()
    @staticmethod
    def clean(value, limit):
        if not isinstance(value,str) or not value.strip() or len(value)>limit: raise BusinessError('Dato inválido')
        return value.strip()
    @staticmethod
    def ident(value):
        if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',value): raise BusinessError('Identificador inválido')
        return value
    def save_plan(self, plan_id, name, amount_minor, active=True):
        self.ident(plan_id); name=self.clean(name,100)
        if type(amount_minor) is not int or not 0<amount_minor<=100000000: raise BusinessError('Importe inválido')
        with self.connection() as c:
            c.execute('INSERT INTO plans VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, amount_minor=excluded.amount_minor, active=excluded.active',(plan_id,name,amount_minor,int(active)))
    def plans(self):
        with self.connection() as c: return [dict(r) for r in c.execute('SELECT id,name,amount_minor FROM plans WHERE active=1 ORDER BY name')]
    def create_draft(self, plan_id):
        self.ident(plan_id)
        with self.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            p=c.execute('SELECT amount_minor FROM plans WHERE id=? AND active=1',(plan_id,)).fetchone()
            if not p: raise BusinessError('Plan no disponible')
            key=secrets.token_urlsafe(24); stamp=now()
            c.execute('INSERT INTO drafts VALUES(?,?,?,?,?,?)',(key,plan_id,p['amount_minor'],'draft',stamp,stamp))
            return {'id':key,'plan':plan_id,'amount_minor':p['amount_minor'],'status':'draft','membership_active':False}
    def request_payment(self, draft_id):
        self.ident(draft_id)
        with self.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            d=c.execute('SELECT * FROM drafts WHERE id=?',(draft_id,)).fetchone()
            if not d or d['status']!='draft': raise BusinessError('Solicitud no disponible')
            old=c.execute('SELECT id,amount_minor,status FROM payment_requests WHERE draft=?',(draft_id,)).fetchone()
            if old: return dict(old)|{'qr':None,'membership_active':False}
            key=secrets.token_urlsafe(24)
            c.execute('INSERT INTO payment_requests VALUES(?,?,?,?,?)',(key,draft_id,d['amount_minor'],'not_connected',now()))
            return {'id':key,'amount_minor':d['amount_minor'],'status':'not_connected','qr':None,'membership_active':False}
    def save_benefit(self, benefit_id,title,terms,active=True):
        self.ident(benefit_id); title=self.clean(title,100); terms=self.clean(terms,500)
        with self.connection() as c:
            c.execute('INSERT INTO benefits VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,terms=excluded.terms,active=excluded.active',(benefit_id,title,terms,int(active)))
    def benefits(self):
        with self.connection() as c: return [dict(r) for r in c.execute('SELECT id,title,terms FROM benefits WHERE active=1 ORDER BY title')]
    def issue_coupon(self, benefit_id):
        self.ident(benefit_id)
        with self.connection() as c:
            c.execute('BEGIN IMMEDIATE')
            b=c.execute('SELECT * FROM benefits WHERE id=? AND active=1',(benefit_id,)).fetchone()
            if not b: raise BusinessError('Beneficio no disponible')
            code=secrets.token_urlsafe(18)
            c.execute('INSERT INTO coupons VALUES(?,?,?,NULL)',(code,benefit_id,now()))
            return {'code':code,'title':b['title'],'terms':b['terms'],'status':'issued'}
    def redeem_coupon(self, code):
        self.ident(code)
        with self.connection() as c:
            result=c.execute('UPDATE coupons SET redeemed=? WHERE code=? AND redeemed IS NULL AND benefit IN (SELECT id FROM benefits WHERE active=1)',(now(),code))
            if result.rowcount!=1: raise BusinessError('Cupón inválido, desactivado o usado')
            return {'status':'redeemed'}
    def request_attendance(self, reference):
        reference=self.clean(reference,64)
        self.ident(reference)
        key=secrets.token_urlsafe(24)
        with self.connection() as c:
            c.execute('INSERT INTO attendance_requests VALUES(?,?,?,?)',(key,reference,'pending_verification',now()))
        return {'id':key,'status':'pending_verification','access_authorized':False}
