"""Offline Responses tests. No network or provider credentials."""
from io import BytesIO
import json
from urllib.error import HTTPError, URLError
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from business.campaign_provider import generate_copy

COPY=dict(headline='Cafea de dimineață',message='Doar achizițiile confirmate de comerciant contează.',
          visual_brief='Portrait with a coffee cup',cta='Participă',watermark_text='Other',
          motion_storyboard='',alt_text='Ceașcă de cafea')


def output(**changes):
    return {'status':'completed','output':[{'content':[{'type':'output_text',
            'text':json.dumps({**COPY,**changes})}]}]}


def error(status,code=''):
    return HTTPError('https://api.openai.com',status,'test',{},
                     BytesIO(json.dumps({'error':{'code':code}}).encode()))


class CampaignProviderTests(unittest.TestCase):
    def generate(self,*responses,format='image',backup='backup'):
        self.calls=[]
        def send(req,timeout):
            self.assertEqual(req.full_url,'https://api.openai.com/v1/responses')
            self.assertEqual(timeout,18)
            self.calls.append(json.loads(req.data))
            response=responses[len(self.calls)-1]
            if isinstance(response,Exception):
                raise response
            return BytesIO(response if isinstance(response,bytes) else json.dumps(response).encode())
        body=dict(instructions='Locked facts',model='primary',input=[{'role':'user','content':'photo'}],
                  text={'format':{'strict':True}})
        with patch.dict('os.environ',PRUVS_CAMPAIGN_AI_FALLBACK_MODEL=backup):
            return generate_copy(body,'test',format,'Merchant',send,18)

    def test_primary(self):
        draft,backup=self.generate(output())
        self.assertFalse(backup)
        self.assertEqual(draft.watermark_text,'Merchant')
        self.assertEqual(draft.headline,COPY['headline'])
        self.assertEqual(len(self.calls),1)

    def test_recoverable(self):
        for bad in [None,{},b'bad',b'x'*100001,{'output':[None]}, {'output':[{'content':[None]}]},
                    {'status':'incomplete'}, {'status':'failed','error':{'code':'server_error'}},
                    output(headline='      '),output(message='Get 10% off now'),output(cta='20 lei'),
                    output(headline='x'*101),output(unexpected=True),output(message='Adună 5 bonuri azi'),
                    URLError('test'),TimeoutError(),error(408),error(429),error(500),error(502),
                    error(503),error(504),error(404,'model_not_found')]:
            with self.subTest(case=str(bad)[:70]):
                draft,backup=self.generate(bad,output())
                self.assertTrue(backup)
                self.assertEqual([x['model'] for x in self.calls],['primary','backup'])
                for field in ('input','text'):
                    self.assertEqual(self.calls[0][field],self.calls[1][field])

    def test_no_retry(self):
        for bad in [error(400),error(401),error(403),error(404),error(429,'insufficient_quota'),
                    {'output':[{'content':[{'type':'refusal'}]}]},
                    {'status':'incomplete','incomplete_details':{'reason':'content_filter'}}]:
            with self.subTest(case=str(bad)),self.assertRaises(HTTPException):
                self.generate(bad)
            self.assertEqual(len(self.calls),1)

    def test_bounded(self):
        with self.assertRaises(HTTPException):
            self.generate(error(503),output(),format='video')
        self.assertEqual(len(self.calls),2)
        with self.assertRaises(HTTPException):
            self.generate(error(503),backup='')
        self.assertEqual(len(self.calls),1)
