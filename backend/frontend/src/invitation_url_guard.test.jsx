import {describe,it,expect} from 'vitest';
import {validInvitationUrl} from './professional/InviteDialog';
describe('invitation URL validation',()=>{
 it('rejects broken undefined URLs and wrong origins',()=>{
  expect(validInvitationUrl('undefined/join/abc','bill','https://pruvs.io')).toBe(false);
  expect(validInvitationUrl('https://other.example/join/abc','bill','https://pruvs.io')).toBe(false);
  expect(validInvitationUrl('https://pruvs.io/join/abc','bill','https://pruvs.io')).toBe(true);
  expect(validInvitationUrl('https://stage.example/projects/join/abc','group','https://stage.example')).toBe(true);
 });
});
