import React from 'react';
import {BadgePercent, Bell, BookOpen, ChartColumn, CircleHelp, ClipboardList, CreditCard,
 Files, FolderKanban, Gift, KeyRound, MailOpen, MapPin, Plane, QrCode, ReceiptText,
 ScanLine, Shield, Sparkles, Ticket, UserRound, Users, Wallet, Send, Split, Coins} from 'lucide-react';

const marks={
  account:UserRound, 'account-profile':UserRound, 'account-security':KeyRound, 'account-contact':MailOpen,
  'account-social':Users, 'account-membership':Sparkles, 'account-payments':CreditCard,
  'account-work':Plane,'account-privacy':Shield,'account-support':CircleHelp,preferences:Bell,
  companies:Files, notifications:Bell, login:KeyRound, register:UserRound, reset:Shield, otp:MailOpen,
  bills:Users, history:Files, projects:FolderKanban, expenses:ChartColumn, report:ClipboardList, trip:Plane,
  rewards:MapPin,wallet:Wallet,receipts:ReceiptText,receipt:ReceiptText,upload:ScanLine,
  inbox:MailOpen,join:QrCode, invite:Send, subscription:Sparkles, support:CircleHelp,
  terms:BookOpen, privacy:Shield, gift:Gift, discount:BadgePercent, voucher:Ticket, split:Split,tip:Coins
};

export function Mark({kind,small=false}){
  const Symbol=marks[kind]||ReceiptText;
  if(small)return <Symbol size={20} aria-hidden="true" className="motion-symbol"/>;
  return <svg viewBox="0 0 72 64" aria-hidden="true" className="motion-mark" key={kind}>
    <path d="M12 18Q9 11 19 9L46 4Q54 3 55 12L60 43Q61 51 53 53L27 58Q18 60 17 51Z" fill="var(--tint)"/>
    <g className="motion-ticket">
      <rect x="17" y="12" width="46" height="44" rx="13" fill="var(--action)"/>
      <Symbol x="27" y="21" width="26" height="26" color="white" strokeWidth="1.85"/>
    </g>
    <path className="motion-spark" d="M13 34Q14 44 24 45Q14 46 13 56Q12 46 2 45Q12 44 13 34" fill="var(--mint)" stroke="var(--ink)" strokeWidth="1.4"/>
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
