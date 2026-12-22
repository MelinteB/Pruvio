import React from 'react';
import {it,expect,vi} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import ScanProgress from './ScanProgress';

it('keeps scan progress modal until the result and releases page scrolling',()=>{
  const proto = HTMLDialogElement.prototype;
  const show = proto.showModal, close = proto.close;
  const overflow = document.body.style.overflow;
  proto.showModal = function(){this.setAttribute('open','')};
  proto.close = function(){this.removeAttribute('open')};
  try {
    const cancel = vi.fn();
    const view = render(<ScanProgress upload={50} cancel={cancel}/>);
    expect(screen.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('10');
    expect(document.body.style.overflow).toBe('hidden');
    view.rerender(<ScanProgress upload={100} ro cancel={cancel}/>);
    fireEvent.click(screen.getByRole('button',{name:'Oprește așteptarea'}));
    expect(cancel).toHaveBeenCalledTimes(1);
    view.rerender(<ScanProgress upload={101} cancel={cancel}/>);
    expect(screen.queryByRole('button')).toBeNull();
    view.unmount();
    expect(document.body.style.overflow).toBe(overflow);
  } finally {
    cleanup();
    if(show) proto.showModal=show; else delete proto.showModal;
    if(close) proto.close=close; else delete proto.close;
  }
});
