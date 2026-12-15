import React from 'react';
import {BadgePercent, Bell, BookOpen, ChartColumn, CircleHelp, ClipboardList, CreditCard,
 Files, FolderKanban, Gift, KeyRound, MailOpen, MapPin, Plane, QrCode, ReceiptText,
 ScanLine, Shield, Ticket, UserRound, Users, Wallet, Send, Split, Coins} from 'lucide-react';

const marks={
  account:UserRound, 'account-profile':UserRound, 'account-security':KeyRound, 'account-contact':MailOpen,
  'account-social':Users, 'account-membership':BadgePercent, 'account-payments':CreditCard,
  'account-work':Plane,'account-privacy':Shield,'account-support':CircleHelp,preferences:Bell,
  companies:Files, notifications:Bell, login:KeyRound, register:UserRound, reset:Shield, otp:MailOpen,
  bills:Users, history:Files, projects:FolderKanban, expenses:ChartColumn, report:ClipboardList, trip:Plane,
  rewards:MapPin,wallet:Wallet,receipts:ReceiptText,receipt:ReceiptText,upload:ScanLine,
  inbox:MailOpen,join:QrCode, invite:Send, subscription:CreditCard, support:CircleHelp,
  terms:BookOpen, privacy:Shield, gift:Gift, discount:BadgePercent, voucher:Ticket, split:Split,tip:Coins
};

const motionFamilies={
  bills:'split',split:'split',join:'split',invite:'split',projects:'split',
  upload:'scan',receipt:'scan',receipts:'scan',history:'document',report:'document',companies:'document',expenses:'document',
  rewards:'reward',wallet:'reward',gift:'reward',voucher:'reward',discount:'reward',tip:'reward',subscription:'reward',
  login:'secure',register:'secure',reset:'secure',otp:'secure','account-security':'secure',privacy:'secure',
  inbox:'signal',notifications:'signal',preferences:'signal'
};
export function Mark({kind,small=false}){
  const Symbol=marks[kind]||ReceiptText;
  if(small)return <Symbol size={20} aria-hidden="true" className="motion-symbol"/>;
  return <svg viewBox="0 0 72 64" aria-hidden="true" className="motion-mark" data-motion={motionFamilies[kind]||"default"} key={kind}>
    <rect className="motion-back" x="9" y="7" width="46" height="44" rx="13" fill="var(--soft)"/>
    <path className="motion-trace" d="M8 32V20Q8 7 21 7H41" fill="none" stroke="var(--action)" strokeWidth="1.5" strokeLinecap="round" opacity=".42"/>
    <g className="motion-ticket">
      <rect x="17" y="12" width="46" height="44" rx="13" fill="var(--action)"/>
      <Symbol x="27" y="21" width="26" height="26" color="white" strokeWidth="1.85"/>
    </g>

  </svg>;
}

export function ScreenMark({kind}){
  const [,page,child]=window.location.pathname.split('/');
  const type=kind||(page==='expenses'&&child?(child==='new'?'trip':'report'):child&&marks[child]?child:page);
  return Object.hasOwn(marks,type)?<Mark kind={type}/>:null;
}

export function Placeholder(){
  return <span aria-hidden="true" className="motion-placeholder"><i/><i/><i/></span>;
}
