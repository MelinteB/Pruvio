import {describe,it,expect} from 'vitest';
import {currentOffers} from './Rewards';
describe('campaign expiry',()=>{
 it('removes expired and malformed dated offers, preserves standalone and live',()=>{
  const now=Date.parse('2026-12-14T12:00:00Z');
  const offers=[{id:'expired',campaign_expires_at:'2026-12-14T11:59:59Z'},{id:'exact',campaign_expires_at:'2026-12-14T12:00:00Z'},{id:'live',campaign_expires_at:'2026-12-14T12:00:01Z'},{id:'standalone'},{id:'invalid',campaign_expires_at:'invalid'}];
  expect(currentOffers(offers,now).map(o=>o.id)).toEqual(['live','standalone']);
 });
});