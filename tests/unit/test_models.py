from uuid import uuid4
import pytest
from pydantic import ValidationError
from users.main import UserIn
from nfts.main import NftIn, register_nft

@pytest.mark.parametrize('email', ['bad', '', 'a@b', 'a b@c.ru'])
def test_bad_email(email):
    with pytest.raises(ValidationError):
        UserIn(email=email, display_name='Seller')

def test_email_normalization():
    u = UserIn(email=' A@EXAMPLE.ORG ', display_name=' Seller ')
    assert u.email == 'a@example.org'
    assert u.display_name == 'Seller'

@pytest.mark.parametrize('field,value', [
    ('title', ' '), ('owner_id', 'wrong'),
    ('metadata_uri', 'not a url')])
def test_invalid_nft(field, value):
    data = dict(owner_id=str(uuid4()), title='Art',
                metadata_uri='https://example.org/nft.json')
    data[field] = value
    with pytest.raises(ValidationError):
        NftIn(**data)

def test_checker_precedes_write():
    calls = []
    class Repo:
        def put(self, data):
            calls.append('write')
            return data
    def checker(owner):
        calls.append('check')
    body = NftIn(owner_id=uuid4(), title='Art',
        metadata_uri='https://example.org/nft.json')
    result = register_nft(Repo(), checker, body)
    assert calls == ['check', 'write']
    assert result['status'] == 'CREATED'

def test_failed_check_prevents_write():
    class Repo:
        def put(self, data):
            pytest.fail('write must not occur')
    def checker(owner):
        raise ValueError('unknown owner')
    body = NftIn(owner_id=uuid4(), title='Art',
        metadata_uri='https://example.org/nft.json')
    with pytest.raises(ValueError):
        register_nft(Repo(), checker, body)
