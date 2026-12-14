"""Movies survive gallery saves and legacy attached movies remain discoverable."""
from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from business import pilot_v05, media_v067, campaign_gallery_v0624 as galleries
from business import pilot_readiness_v069
from business.db import Base
from business.models import Merchant, Store, Program, Promotion, utcnow
from business.media_assets_v0725 import CampaignMediaAsset


@pytest.fixture
def campaign(monkeypatch):
    monkeypatch.setenv('PRUVS_CAMPAIGN_MEDIA_HOSTS','media.example.test')
    cfg={'PRUVS_CAMPAIGN_MEDIA_PUBLIC_BASE_URL':'https://media.example.test'}
    monkeypatch.setattr(galleries,'bucket_config',lambda:cfg)
    monkeypatch.setattr(media_v067,'bucket_config',lambda:cfg)
    monkeypatch.setattr(galleries,'read_merchant_campaign_source',lambda *args:b'normalized-photo')
    monkeypatch.setattr(pilot_readiness_v069,'merchant_acquisition_ready',lambda *args:True)
    engine=create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine,expire_on_commit=False) as db:
        merchant=Merchant(name='Cafe',status='active')
        db.add(merchant);db.flush()
        store=Store(merchant_id=merchant.id,name='Cafe',address='Bucharest',latitude=44.4,longitude=26.1,active=True)
        db.add(store);db.flush()
        program=Program(merchant_id=merchant.id,store_id=store.id,title='Coffee loyalty',
                        stamps_required=3,min_purchase_minor=100,reward_minor=500,status='published')
        db.add(program);db.flush()
        staff=SimpleNamespace(id='owner',merchant_id=merchant.id,role='owner')
        photos=[f'campaigns/{merchant.id}/sources/'+letter*32+'.jpg' for letter in ('a','b')]
        movie=f'campaigns/{merchant.id}/renders/'+('c'*32)+'.mp4'
        for key in photos+[movie]:
            db.add(CampaignMediaAsset(media_key=key,merchant_id=merchant.id,
                                     asset_kind='render' if key==movie else 'source'))
        db.commit()
        yield db,staff,program,photos,movie
    engine.dispose()


def proposal(program,photos,movie):
    return pilot_v05.PromotionIn(program_id=program.id,headline='Coffee moments',
        message='Return for another delicious visit.',gallery_keys=photos,
        media_url='https://media.example.test/'+movie,media_type='video/mp4',
        media_alt='Coffee movie',rendered_media_key=movie)


def test_movie_and_source_photos_survive_create_update_and_customer_discovery(campaign):
    db,staff,program,photos,movie=campaign
    payload=proposal(program,photos,movie)
    created=pilot_v05.merchant_create_promo(payload,staff=staff,db=db)
    promo=db.get(Promotion,created['id'])
    assert promo.media_type=='video/mp4'
    assert promo.media_url==payload.media_url
    assert [a['media_key'] for a in created['gallery']]==photos
    assert db.get(CampaignMediaAsset,movie).promotion_id==promo.id

    updated=pilot_v05.update_promotion_draft(promo.id,payload,staff=staff,db=db)
    assert updated['media_url']==payload.media_url
    assert updated['media_type']=='video/mp4'
    assert [a['media_key'] for a in updated['gallery']]==photos
    promo.status='published';promo.published_at=utcnow();promo.expires_at=utcnow()+timedelta(days=1)
    db.commit()
    public=pilot_v05.public_promotions(limit=12,db=db)[0]
    assert public['media_url']==payload.media_url
    assert public['media_type']=='video/mp4'
    assert len(public['gallery'])==2
    assert 'media_assets' not in public


def test_recovers_a_movie_hidden_by_an_older_gallery_save_without_rewriting_the_database(campaign):
    db,staff,program,photos,movie=campaign
    created=pilot_v05.merchant_create_promo(proposal(program,photos,movie),staff=staff,db=db)
    promo=db.get(Promotion,created['id'])
    # Reproduce the old save bug: main media was overwritten, registry retained MP4.
    promo.media_url='https://media.example.test/'+photos[0];promo.media_type='image/jpeg'
    db.commit()
    for include_keys in (False,True):
        recovered=pilot_v05.promo_json(promo,db,include_media_keys=include_keys)
        assert recovered['media_type']=='video/mp4'
        assert recovered['media_url']=='https://media.example.test/'+movie
        assert len(recovered['gallery'])==2
        assert ('media_assets' in recovered) is include_keys
    assert promo.media_type=='image/jpeg'


def test_gallery_only_save_detaches_movie_and_does_not_recover_it(campaign):
    db,staff,program,photos,movie=campaign
    payload=proposal(program,photos,movie)
    created=pilot_v05.merchant_create_promo(payload,staff=staff,db=db)
    gallery_payload=payload.model_copy(update={
        'media_url':'https://media.example.test/'+photos[0],
        'media_type':'image/jpeg','rendered_media_key':None})
    result=pilot_v05.update_promotion_draft(created['id'],gallery_payload,staff=staff,db=db)
    assert result['media_type']=='image/jpeg'
    assert db.get(CampaignMediaAsset,movie).promotion_id is None
    assert len(result['gallery'])==2


def test_movie_recovery_never_uses_another_merchants_registry_entry(campaign):
    db,staff,program,photos,movie=campaign
    created=pilot_v05.merchant_create_promo(proposal(program,photos,movie),staff=staff,db=db)
    promo=db.get(Promotion,created['id'])
    promo.media_url='https://media.example.test/'+photos[0];promo.media_type='image/jpeg'
    db.get(CampaignMediaAsset,movie).merchant_id='another-merchant'
    db.commit()
    result=pilot_v05.promo_json(promo,db)
    assert result['media_type']=='image/jpeg'
    assert result['media_url']==promo.media_url
