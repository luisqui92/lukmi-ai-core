import unittest
from fitness.delivery_status import delivery_statuses,message_ref

class DeliveryTests(unittest.TestCase):
    def test_statuses_and_privacy(self):
        value={"metadata":{"phone_number_id":"123"},"statuses":[{"id":"wamid.test","status":"failed","recipient_id":"59112345678","errors":[{"code":131049,"message":"private"}]}]}
        payload={"object":"whatsapp_business_account","entry":[{"changes":[{"field":"messages","value":value}]}]}
        self.assertEqual(list(delivery_statuses(payload,"123")),[{"ref":message_ref("wamid.test"),"status":"failed","codes":[131049]}])
        self.assertEqual(list(delivery_statuses(payload,"456")),[])
        self.assertNotIn("59112345678",str(list(delivery_statuses(payload,"123"))))
