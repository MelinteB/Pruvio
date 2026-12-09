import React from 'react';
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { request } from './api';
import { OperationsOverview, SubscriptionOverview } from './AdminDashboard';
import AdminRecordList from './AdminRecordList';

vi.mock('./api', () => ({ request: vi.fn() }));
afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe('Core Admin dashboard', () => {
  it('opens the exact record category and status selected on the chart', async () => {
    request.mockResolvedValue({
      dates: ['2026-12-09'],
      datasets: { users: { total: 3, daily: [1], statuses: [{ status: 'blocked', count: 2 }] } },
    });
    const openRecords = vi.fn();
    render(<OperationsOverview openRecords={openRecords}/>);
    fireEvent.click(await screen.findByRole('button', { name: /blocked/ }));
    expect(openRecords).toHaveBeenCalledWith('users', 'blocked');
    fireEvent.click(screen.getByRole('button', { name: '7 days' }));
    expect(request).toHaveBeenLastCalledWith('/admin/management-overview?days=7');
  });

  it('applies date and status conditions together with search and requests server sort', () => {
    const onApply = vi.fn();
    const onSort = vi.fn();
    render(<AdminRecordList entity="users" info={{ pk: 'id', label: 'Users', fields: [
      { name: 'id', type: 'INTEGER' }, { name: 'status', type: 'VARCHAR' },
      { name: 'created_at', type: 'DATETIME' },
    ] }} records={{ data: { rows: [{ id: 8, status: 'blocked' }], total: 1 } }}
      q="" conditions={[]} legacyFilter={{ field: '' }} sort="" direction="desc" limit={25} offset={0}
      onApply={onApply} onSort={onSort}/>);
    fireEvent.click(screen.getByRole('button', { name: 'Filters' }));
    fireEvent.click(screen.getByRole('button', { name: 'Add condition' }));
    fireEvent.change(screen.getByLabelText('Field'), { target: { value: 'status' } });
    fireEvent.change(screen.getByLabelText('Value'), { target: { value: 'blocked' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add condition' }));
    fireEvent.change(screen.getAllByLabelText('Field')[1], { target: { value: 'created_at' } });
    fireEvent.change(screen.getAllByLabelText('Condition')[1], { target: { value: 'gte' } });
    fireEvent.change(screen.getAllByLabelText('Value')[1], { target: { value: '2026-12-09' } });
    fireEvent.change(screen.getByRole('textbox', { name: 'Search records' }), { target: { value: 'Bogdan' } });
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }));
    expect(onApply).toHaveBeenCalledWith('Bogdan', [
      { field: 'status', operator: 'eq', value: 'blocked' },
      { field: 'created_at', operator: 'gte', value: '2026-12-09' },
    ]);
    fireEvent.click(within(screen.getByRole('columnheader', { name: 'ID' })).getByRole('button'));
    expect(onSort).toHaveBeenCalledWith('id');
  });

  it('shows checkout attempts separately from acquisitions and links subscription users', async () => {
    request.mockImplementation(path => Promise.resolve(path.includes('subscription-acquisitions') ? {
      dates: ['2026-12-09'], rows: [{ user_id: 8, paid_day: '2026-12-09', amount_minor: 1999, currency: 'ron', plan: 'plus' }],
      truncated: false,
    } : {
      summary: { active: 1, renewing: 1, ending: 0, attention: 0, checkouts: 3 },
      distribution: [{ plan: 'plus', status: 'active', count: 1 }], total: 1,
      rows: [{ user_id: 8, name: 'Core customer', plan: 'plus', status: 'active', cancel_at_period_end: false }],
    }));
    const openUser = vi.fn();
    render(<SubscriptionOverview openUser={openUser}/>);
    expect(await screen.findByRole('img', { name: 'Paid initial invoices, 1' })).toBeTruthy();
    expect(screen.getByText('Checkout attempts').previousElementSibling.textContent).toBe('3');
    fireEvent.click(await screen.findByRole('button', { name: 'Core customer' }));
    expect(openUser).toHaveBeenCalledWith(8);
    fireEvent.change(screen.getByLabelText('Plan'), { target: { value: 'plus' } });
    expect(request.mock.calls.some(([path]) => path.includes('plan=plus'))).toBe(true);
  });
});
