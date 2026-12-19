"""Exercise the actual validation functions without importing either service's database."""
import ast
import os
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

import unittest
from unittest.mock import patch
from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError


def functions(path, names):
    path = Path(__file__).resolve().parents[1] / path
    tree = ast.parse(path.read_text(encoding="utf-8"))
    tree.body = [node for node in tree.body if getattr(node, 'name', None) in names]
    exec(compile(tree, str(path), 'exec'), globals())


MAX_UPLOAD_B64 = 8_000_000
functions('app/react_app/loyalty_v06.py', {'DevicePoint','CustomerCodeRequest','manual_location_allowed','receipt_location'})
functions('business/pilot_v06.py', {'require_receipt_location','check_distance','receipt_radius','receipt_policy'})
store = SimpleNamespace(latitude=44.42,longitude=26.10)
here = vars(store)
far = dict(here,longitude=26.16)


def submit(pair, gps=None, source='manual'):
    data=CustomerCodeRequest(program_id='a'*36,share_consent=True,location_source=source,gps=gps,**pair)
    result=receipt_location(data)
    require_receipt_location({'location':result},store)
    return result


class ReceiptCoordinates(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,PRUVS_RECEIPT_LOCATION_CHECK_ENABLED='true',
                       PRUVS_RECEIPT_LOCATION_RADIUS_METERS='500',PRUVS_LOCATION_TEST_MODE='false')
        env.start()
        self.addCleanup(env.stop)

    def test_manual_correction_retains_reported_fix(self):
        result=submit(dict(here,latitude=44.421),here,'current')
        self.assertEqual(result['gps'],here)
        self.assertEqual(result['source'],'manual')
        self.assertEqual(submit(here,here,'scan')['source'],'scan')

    def test_strict_requires_both_points_in_range(self):
        for pair,gps in [(here,far),(far,here),(here,None),({},None),({'longitude':26.1},here)]:
            with self.subTest(pair=pair,gps=gps):
                with self.assertRaises(HTTPException) as exc:
                    submit(pair,gps)
                self.assertEqual(exc.exception.status_code,422)

    def test_staging_manual_still_checks_radius(self):
        os.environ['PRUVS_LOCATION_TEST_MODE']='true'
        self.assertEqual(submit(here)['source'],'manual_test')
        self.assertEqual(submit(here,far)['source'],'manual')
        with self.assertRaises(HTTPException):
            submit(far)

    def test_bad_original_fix(self):
        for value in [181,float('nan'),float('inf'),True]:
            with self.subTest(value=value), self.assertRaises(ValidationError):
                submit(here,dict(here,longitude=value))

    def test_policy_is_optional(self):
        self.assertEqual(receipt_policy(store),{'required':True,'radius_m':500,'allow_manual':False,'store':here})
        del os.environ['PRUVS_RECEIPT_LOCATION_CHECK_ENABLED']
        self.assertEqual(receipt_policy(store),{'required':False})
        require_receipt_location({},store)

    def test_business_rejects_missing_original_gps_even_with_signed_coordinates(self):
        with self.assertRaises(HTTPException):
            require_receipt_location({'location':here},store)
        os.environ['PRUVS_LOCATION_TEST_MODE']='true'
        require_receipt_location({'location':here},store)
        self.assertTrue(receipt_policy(store)['allow_manual'])
