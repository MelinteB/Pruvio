import React from 'react';
import {render,fireEvent,screen,cleanup} from '@testing-library/react';
import {it,vi,expect,afterEach} from 'vitest';
import SubscriptionCheck from './SubscriptionCheck';
import {request} from './api';
vi.mock('./api',()=>({request:vi.fn()}));
vi.mock('./i18n',()=>({getLanguage:()=> 'en'}));
afterEach(()=>{cleanup();vi.resetAllMocks();});
it('checks only on demand and shows plan differences',async()=>{
 request.mockResolvedValue({state:'mismatch',differences:['plan','expiry']});
 render(<SubscriptionCheck userId={7}/>);
 expect(request).not.toHaveBeenCalled();
 const button=screen.getByText('Check access');
 fireEvent.click(button);fireEvent.click(button);
 await screen.findByText(/Access differs · plan, expiry date/);
 expect(request).toHaveBeenCalledTimes(1);
 expect(request).toHaveBeenCalledWith('/commerce/billing/admin/subscriptions/7/check');
});
it('removes a stale match on lookup failure',async()=>{
 request.mockResolvedValueOnce({state:'verified'}).mockRejectedValueOnce(new Error('private'));
 render(<SubscriptionCheck userId={8}/>);
 fireEvent.click(screen.getByText('Check access'));
 await screen.findByText(/Subscription and access match/);
 fireEvent.click(screen.getByText('Check access'));
 await screen.findByText(/Check unavailable/);
 expect(screen.queryByText(/access match|private/)).toBeNull();
});
