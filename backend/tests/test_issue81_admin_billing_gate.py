import pytest
from business.platform_admin_policy import PolicyDenied
from business.platform_admin_billing_gate import require_test_write, require_no_linked_subscribers

DEFAULT=dict(enabled=True,stage=True,production=False,mode='test',key_is_test=True,
             core_database='pruvs_core_staging',business_database='pruvs_business_staging',
             action='save',confirmation='TEST_ONLY_SAVE')

@pytest.mark.parametrize('change',[{'enabled':False},{'stage':False},{'production':True},
    {'mode':'live'},{'key_is_test':False},{'core_database':'pruvio'},
    {'business_database':'pruvs_business'},{'confirmation':'YES'},{'action':'refund'}])
def test_fail_closed(change):
    with pytest.raises(PolicyDenied):
        require_test_write(**(DEFAULT|change))

def test_only_test_write_allowed():
    require_test_write(**DEFAULT)
    require_test_write(**(DEFAULT|{'action':'publish','confirmation':'TEST_ONLY_PUBLISH'}))

def test_linked_subscribers_blocked():
    require_no_linked_subscribers(0)
    with pytest.raises(PolicyDenied):
        require_no_linked_subscribers(1)
