import unittest
from unittest.mock import patch
from datetime import date, datetime
from app import routes as app


class PublicPages(unittest.TestCase):
    def test_public_views(self):
        client=app.app.test_client()
        record=dict(cert_id="DEMSC26xxxxxxxx",student_name="Sample Recipient",usn="TEST001",
                    event_name="Design Forum",event_date=date.today(),club_code="SC",club_name="Sample Club",
                    status="valid",created_at=datetime.now(),kind="winner",position=1)
        with patch.dict(app.app.config,TESTING=True,SECRET_KEY="test"), patch.object(app.db,"one") as lookup:
            home = client.get("/").data
            self.assertIn(b"printScene", home)
            self.assertIn(b'class="footerBrand"', home)
            self.assertIn(b'id="how-it-works"', home)
            unknown = self.unknown(client, lookup)
            self.assertIn("ID doesn’t exist".encode(), unknown)
            self.assertNotIn(b'class="verificationSeal"', unknown)
            lookup.return_value=record
            data=client.get("/v/DEMSC26xxxxxxxx").data
            for word in (b"Sample Recipient",b"Valid",b"Design Forum",b"Sample Club",b"IST",b"1st"):
                self.assertIn(word,data)
            self.assertIn(b'class="verificationSeal"', data)
            self.assertNotIn(b"Compare before",data)
            record["status"]="withdrawn"
            withdrawn = client.get("/v/DEMSC26xxxxxxxx").data
            self.assertIn(b"Withdrawn", withdrawn)
            self.assertNotIn(b'class="verificationSeal"', withdrawn)
            malformed = client.get("/v/no").data
            self.assertIn("ID doesn’t exist".encode(), malformed)
            self.assertIn(b"Check the ID format and re-enter the certificate ID.", malformed)

    def unknown(self,client,lookup):
        lookup.return_value=None
        return client.get("/v/DEMSC26xxxxxxxx").data
