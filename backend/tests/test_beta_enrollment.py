import os
import unittest
from unittest.mock import patch
from app.beta_enrollment import enrollment, require_invitation


class Beta(unittest.TestCase):
    def setUp(self):
        scope=patch.dict(os.environ, {"RENDER_SERVICE_ID":"test"}, clear=True)
        scope.start()
        self.addCleanup(scope.stop)

    def test_closed_and_invalid(self):
        self.assertEqual(enrollment().mode,"paused")
        for mode in ("open","development","invite","", "paused"):
            os.environ["PRUVS_BETA_MODE"]=mode
            with self.assertRaises(ValueError):
                require_invitation("member@example.invalid")

    def test_exact_address_and_no_disclosure(self):
        os.environ.update(PRUVS_BETA_MODE="invite", PRUVS_BETA_EMAILS="Member@example.invalid, member@example.invalid")
        require_invitation(" MEMBER@example.invalid ")
        self.assertEqual(enrollment().report(), dict(mode="invite",limit=25,invited=1))
        self.assertNotIn("@",repr(enrollment()))
        for email in (None,"","member+other@example.invalid","member@example.invalid.test"):
            with self.assertRaises(ValueError):
                require_invitation(email)
        os.environ["PRUVS_BETA_MODE"]="paused"
        with self.assertRaises(ValueError):
            require_invitation("member@example.invalid")

    def test_over_limit_closes_whole_list(self):
        os.environ["PRUVS_BETA_MODE"]="invite"
        for cap in (25,100,500):
            os.environ["PRUVS_BETA_LIMIT"]=str(cap)
            os.environ["PRUVS_BETA_EMAILS"]=",".join(f"u{i}@example.invalid" for i in range(cap))
            require_invitation("u0@example.invalid")
            os.environ["PRUVS_BETA_EMAILS"]+=",extra@example.invalid"
            with self.assertRaises(ValueError):
                require_invitation("u0@example.invalid")
        os.environ.update(PRUVS_BETA_LIMIT="26",PRUVS_BETA_EMAILS="u0@example.invalid")
        self.assertEqual(enrollment().mode,"invalid")
