import json
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from app.react_app.receipt_location import parse_location, attach_locations

@pytest.mark.parametrize('bad', [
    {}, {'latitude':0,'longitude':0}, {'latitude':True,'longitude':0,'source':'device'},
    {'latitude':0,'longitude':181,'source':'manual'},
    {'latitude':91,'longitude':10,'source':'device'},
    {'latitude':0,'longitude':None,'source':'device'},
    {'latitude':0,'longitude':10,'source':'wrong'},
    {'latitude':0,'longitude':10,'source':'device','gps':{}},
    {'latitude':float('nan'),'longitude':10,'source':'device'},
])
def test_bad_admin_location(bad):
    with pytest.raises(ValueError):
        parse_location(json.dumps(bad))

def test_only_selected_receipt_has_location():
    assert parse_location(None) is None
    point=parse_location('{"latitude":0,"longitude":-73.12345678,"source":"manual"}')
    assert point == dict(latitude=0,longitude=-73.123457,source='manual')
    with Session(create_engine('sqlite://')) as db:
        db.execute(text('CREATE TABLE pruvs_receipt_location (case_id INTEGER PRIMARY KEY, latitude FLOAT, longitude FLOAT, source TEXT)'))
        db.execute(text('INSERT INTO pruvs_receipt_location VALUES (7,:latitude,:longitude,:source)'),point)
        rows=attach_locations(db,[{'id':6},{'id':7}])
        assert rows[0]['latitude'] is None and rows[0]['longitude'] is None
        assert rows[1]['latitude']==0 and rows[1]['location_source']=='manual'
        assert attach_locations(db,[{'case_id':7}],'case_id')[0]['longitude']==-73.123457
