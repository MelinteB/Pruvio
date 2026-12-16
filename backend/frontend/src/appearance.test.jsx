import React from 'react';
import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {Appearance,applyAppearance,initialAppearance,useAppearance} from './Appearance';
import {setLanguage} from './i18n';
import {themePalette} from './themePalette.mjs';

function Controls(){
 useAppearance();
 return <><Appearance compact/><Appearance/></>;
}
afterEach(()=>{
 cleanup();localStorage.removeItem('pruvs-core-appearance');delete document.documentElement.dataset.appearance;
 setLanguage('en');vi.restoreAllMocks();vi.unstubAllGlobals();
});
it('respects device defaults, explicit selection and synchronization across tabs',async()=>{
 vi.stubGlobal('matchMedia',()=>({matches:true}));
 expect(initialAppearance()).toBe('dark');
 applyAppearance('dark');render(<Controls/>);
 fireEvent.click(screen.getByRole('button',{name:'Light'}));
 expect(initialAppearance()).toBe('light');
 await waitFor(()=>expect(screen.getByRole('switch').getAttribute('aria-checked')).toBe('false'));
 localStorage.setItem('pruvs-core-appearance','dark');
 window.dispatchEvent(new StorageEvent('storage',{key:'pruvs-core-appearance'}));
 await waitFor(()=>expect(screen.getByRole('button',{name:'Dark'}).getAttribute('aria-pressed')).toBe('true'));
});
it('switches in Romanian when persistence is disabled',()=>{
 setLanguage('ro');applyAppearance('light');render(<Controls/>);
 vi.spyOn(Storage.prototype,'setItem').mockImplementation(()=>{throw Error()});
 fireEvent.click(screen.getByRole('button',{name:'Întunecat'}));
 expect(document.documentElement.dataset.appearance).toBe('dark');
 expect(screen.getByRole('status').textContent).toContain('temporară');
});
it('keeps printed and machine-readable colors independent of the screen palette',()=>{
 const sample=(selector,prop,value)=>{
   const decl={value,prop,parent:{selector}};
   themePalette.Once({walkDecls(fn){fn(decl)}});
   return decl.value;
 };
 expect(sample('.pruvs-v7151-voucher svg','background','#fff')).toBe('#fff');
 expect(sample('.panel','background','url("x.svg#fff")')).toBe('url("x.svg#fff")');
 expect(sample('.panel','background','white')).toBe('var(--night-panel,white)');
});
