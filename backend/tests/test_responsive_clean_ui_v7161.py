"""Source-level UI regression checks for responsive Core/Business rollout.

CI also runs real Core React component tests/build and Business production bundle.
Actual touch-device and visual viewport QA remain manual release gates.
"""
import re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def read(relative):
    return (ROOT/relative).read_text(encoding='utf-8')

def test_core_brand_is_unique_and_marketing_banners_removed():
    main=read('frontend/src/main.jsx')
    hero=read('frontend/src/professional/BrandExperience.jsx')
    promos=read('frontend/src/PromotionsPreview.jsx')
    assert "import './core-v7161-responsive.css'" in main
    assert main.count('srcSet="/static/pruvs-logo-compact.webp"')==1
    assert 'core-v7160-sidebar-logo' not in main
    assert 'core-v7160-sidebar-feature' not in main
    assert 'BrandPhrase route=' not in main
    assert 'core-v7160-brand-line' not in hero
    assert 'core-v7160-floating-mark' not in hero
    assert 'core-v7160-bottom-guide' not in hero
    assert 'Offers from participating businesses' not in promos
    assert "request('/loyalty/promotions')" in promos
    assert '<CampaignCarousel campaigns={items}' in promos

def test_home_has_optional_offers_and_welcome_actions():
    main=read('frontend/src/main.jsx')
    history=read('frontend/src/Receipts.jsx')
    assert '<History home>{PRUVS_REWARDS_UI_ENABLED&&<PromotionsPreview/>}</History>' in main
    assert 'export function History({home=false,billsOnly=false,children=null})' in history
    assert '<HomeWelcome user={user} activity={activity}>{children}</HomeWelcome>' in history
    assert '<HomeActivity data={data}' in history
    assert '{!home&&<Title eyebrow={t("YOUR BILL LIBRARY")}' in history
    assert '!home&&<small className="muted">' in history

def test_core_tablet_phone_and_small_phone_modes():
    code=read('frontend/src/main.jsx')
    css=read('frontend/src/core-v7161-responsive.css')
    for bp in ('@media(max-width:1024px)','@media(max-width:640px)',
               '@media(max-width:375px)'):
        assert bp in css
    assert '.core-experience.with-sidebar .content' in css
    assert 'margin:68px auto 0!important' in css
    assert 'display:none!important' in css
    assert 'grid-template-columns:repeat(5,minmax(0,1fr))' in css
    assert 'core-v7161-scan-tab' in code
    assert 'core-v7161-more-tab' in code
    assert 'role="dialog"' in code
    assert 'aria-modal="true"' in code
    assert 'More navigation' in code
    assert "event.key === 'Escape'" in code
    for route in ('/history','/inbox','/expenses','/account','/subscription','/support'):
        assert route in code
    assert 'env(safe-area-inset-bottom)' in css

def test_business_mobile_drawer_covers_tablet_and_campaign_studio():
    main=read('business_frontend/src/main.jsx')
    css=read('business_frontend/src/business-v0616-responsive.css')
    assert "import './business-v0616-responsive.css'" in main
    assert 'pruvs-business-compact-brand' in main
    assert 'pruvs-business-mobile-login-brand' in main
    assert '@media(max-width:1024px)' in css
    assert '@media(max-width:700px)' in css
    assert '@media(max-width:420px)' in css
    assert '.pruvs-business-2027 .sidebar.show' in css
    assert 'pruvs-business-nav-scrim' in main
    assert 'overflow-x:auto' in css
    assert '.pruvs-campaign-library-filters' in css
    assert '.pruvs-studio-2027-workspace' in css
    assert 'grid-template-columns:minmax(0,1fr)' in css
    assert 'min-height:44px' in css
    assert 'aria-expanded={menu}' in main

def test_location_aware_loyalty_release_guards_and_navigation():
    core=read('app/react_app/loyalty_v06.py')
    business=read('business/pilot_v06.py')
    api=read('business/main.py')
    rewards=read('frontend/src/Rewards.jsx')
    merchant=read('business_frontend/src/main.jsx')
    location=read('business_frontend/src/LocationManager.jsx')
    css=read('frontend/src/core-v7161-responsive.css')
    assert "PRUVS_LOCATION_TEST_MODE" in core
    assert "body['location']=location" in core
    assert 'PRUVS_RECEIPT_LOCATION_CHECK_ENABLED' in business
    assert 'PRUVS_RECEIPT_LOCATION_RADIUS_METERS' in business
    assert "@app.put('/v1/merchant/stores/{store_id}')" in api
    assert 'if not payload.active:management.require_retirable(db,store)' in api
    assert "['Loyalty operations'" in merchant
    assert "method:'PUT'" in location
    assert 'Search area on map' in rewards
    assert 'pruvs-v7166-map-offers' in rewards
    assert '.core-experience .brand-membership .membership-plan-badge{' in css
    badge=css[css.index('.core-experience .brand-membership .membership-plan-badge{'):][:260]
    assert 'display:inline-flex' in badge
    assert 'display:none' not in badge

def test_loyalty_programs_are_grouped_under_locations_in_an_accessible_tree():
    manager=read('business_frontend/src/ProgramManager.jsx')
    css=read('business_frontend/src/style.css')
    assert 'pruvs-program-tree' in manager
    assert '<details className="pruvs-program-branch"' in manager
    assert '<summary>' in manager
    assert 'p.store_id===store.id' in manager
    assert 'No loyalty programs linked to this location.' in manager
    assert 'pruvs-program-orphan' in manager
    assert '@media(max-width:650px)' in css
    assert '@media(prefers-reduced-motion:reduce)' in css

def test_campaign_studio_and_library_show_the_linked_program_location():
    api=read('business/main.py')
    studio=read('business_frontend/src/PromotionConsole.jsx')
    library=read('business_frontend/src/CampaignLibrary.jsx')
    preview=read('business_frontend/src/CorePromotionPreview.jsx')
    assert "store_name=store.name if store else ''" in api
    assert 'Published loyalty program and location' in studio
    assert 'currentProgram?.store_name' in studio
    assert "p.store_name?' · '+p.store_name" in studio
    assert 'p.store_name,p.store_address' in library
    assert 'pruvs-campaign-library-location' in library
    assert 'pruvs-core-preview-location' in preview


def test_core_carousel_keeps_small_campaign_sets_at_card_width():
    carousel = (ROOT / 'frontend/src/CampaignCarousel.jsx').read_text(encoding='utf-8')
    styles = (ROOT / 'frontend/src/campaign-carousel.css').read_text(encoding='utf-8')

    assert "style={{'--campaigns-visible': shownCount}}" in carousel
    assert 'repeat(var(--campaigns-visible, 1), minmax(0, 360px))' in styles
    assert 'justify-content: start' in styles


def test_release_metadata_matches_across_bundles():
    assert re.search(r'RELEASE = "7\.1\.\d+"', read('app/reliability.py'))
    assert 'version:readCoreRelease()' in read('frontend/scripts/stamp-build.mjs')
    assert "'pruvs-shell-v' + CORE_RELEASE" in read('app/static/react-service-worker.js')
    assert 'CLIENT_RELEASE = __PRUVS_CORE_RELEASE__' in read('frontend/src/professional/ReleaseUpdateBanner.jsx')
    business_version=re.search(r"version='(0\.6\.\d+)'", read('business/main.py')).group(1)
    assert f'Pruvs Business · v{business_version}' in read('business_frontend/src/main.jsx')
