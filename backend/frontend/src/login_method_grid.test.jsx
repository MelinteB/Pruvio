import React from 'react';
import { describe, it, expect, vi, afterEach } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import LoginMethodGrid, { LOGIN_METHODS } from './LoginMethodGrid';
import Auth from './Auth';
import { MemoryRouter } from 'react-router-dom';
import { Context } from './common';

afterEach(() => cleanup());

describe('Pruvs Core seven-method sign-in grid', () => {
  it('keeps password login available while providers load', () => {
    const { container } = render(<MemoryRouter>
      <Context.Provider value={{ config: { passkeys: false }, accept: vi.fn() }}>
        <Auth mode="login" />
      </Context.Provider>
    </MemoryRouter>);
    const form = container.querySelector('.auth-card form');
    expect(form).toBeTruthy();
    expect(form.querySelector('button.primary').textContent).toContain('Sign in');
    expect(container.querySelectorAll('.auth-method-tile')).toHaveLength(0);
  });

  it('has seven unique methods in the agreed order', () => {
    expect(LOGIN_METHODS.map(method => method.id)).toEqual([
      'google', 'linkedin', 'yahoo', 'facebook', 'instagram', 'tiktok', 'telegram',
    ]);
    render(<LoginMethodGrid enabledProviders={Object.fromEntries(LOGIN_METHODS.map(m=>[m.id,true]))} onChoose={vi.fn()} />);
    expect(screen.getAllByRole('button')).toHaveLength(7);
    expect(screen.getByRole('group', {name:'Choose how to sign in'})).toBeTruthy();
  });

  it('leaves all social providers unavailable until the backend enables one', () => {
    const onChoose = vi.fn();
    render(<LoginMethodGrid onChoose={onChoose} />);
    for (const name of ['Google', 'LinkedIn', 'Yahoo', 'Facebook', 'Instagram', 'TikTok', 'Telegram']) {
      expect(screen.queryByRole('button',{name})).toBeNull();
    }
    expect(onChoose).not.toHaveBeenCalled();
  });

  it('enables a social method only when the server explicitly reports readiness', () => {
    const onChoose = vi.fn();
    render(<LoginMethodGrid enabledProviders={{google:true,yahoo:false}} onChoose={onChoose}/>);
    fireEvent.click(screen.getByRole('button',{name:'Google'}));
    expect(onChoose).toHaveBeenCalledExactlyOnceWith('google');
    expect(screen.getAllByRole('button')).toHaveLength(1);
  });

  it('disables the entire chooser during an in-progress login', () => {
    render(<LoginMethodGrid enabledProviders={{google:true}} disabled onChoose={vi.fn()}/>);
    expect(screen.getAllByRole('button').every(button=>button.disabled)).toBe(true);
  });
});
