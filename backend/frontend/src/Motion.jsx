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
// Each scene has a silhouette, an independent moving layer and a traced detail.
// Paths are normalized to the same optical grid. No scene conveys transaction success.
const scenes={
  home:['M12 19 Q35 2 56 14 Q69 23 54 41 L43 33 Q51 22 35 21Z','M14 31 Q14 26 20 29 L43 40 Q49 44 41 48 L20 57 Q14 59 14 53Z','M16 17 Q53 5 54 30'],
  bills:['M7 17L37 5L65 17L36 31Z','M7 28L36 42L65 28M7 39L36 54L65 39','M23 17H46'],
  split:['M26 8H46V26H26Z','M5 42H19V55H5ZM29 42H43V55H29ZM53 42H67V55H53Z','M36 26V42M12 42V34H60V42'],
  receipt:['M16 5H43L56 18V58L48 54L40 58L32 54L24 58L16 54Z','M43 5V18H56','M25 25H44M25 33H38M25 43H47'],
  history:['M24 13H60V56H24Z','M17 49V7H51M10 19V41','M32 23H51M32 33H46M32 43H49'],
  expenses:['M9 10H32V30H9ZM40 10H63V30H40ZM9 38H32V54H9Z','M40 38H63V54H40Z','M16 19H25M47 19H56M16 46H25M47 46H56'],
  report:['M9 40V7H40V14H16V40Z','M17 48V15H49V22H25V48Z','M25 22H58V57H25ZM33 32H50M33 40H45M33 48H49'],
  rewards:['M8 16H64V26Q52 32 64 38V48H8V38Q20 32 8 26Z','M46 17V22M46 30V34M46 42V47','M22 25H35M22 34H31'],
  wallet:['M12 20L52 7L56 22H12Z','M9 21H61V52H9Z','M61 30H47Q39 37 47 43H61M49 36H50'],
  projects:['M6 9H24V26H6ZM48 38H66V55H48Z','M6 38H24V55H6ZM48 9H66V26H48Z','M24 18H36V46H48M24 46H36M36 18H48'],
  trip:['M7 12L25 6L46 13L64 6V51L46 58L25 51L7 57Z','M25 6V51M46 13V58','M13 39C28 46 36 10 57 25'],
  signal:['M9 23H63V54H9Z','M9 23L36 42L63 23','M25 14Q36 4 47 14M31 19Q36 14 41 19'],
  profile:['M23 21A13 13 0 1 1 49 21A13 13 0 1 1 23 21','M12 55Q13 38 36 38Q59 38 60 55','M5 24V10H14M58 10H67V24'],
  secure:['M36 5L60 15V31Q58 47 36 58Q14 47 12 31V15Z','M36 13L51 20V32Q48 42 36 48Q24 42 21 32V20Z','M36 24V35'],
  subscription:['M8 52V40H21V52Z','M29 52V26H42V52Z','M50 52V10H63V52ZM8 29L21 18L32 17L42 8'],
  scan:['M20 9H52V55H20Z','M7 20V7H16M56 7H65V20M7 44V57H16M56 57H65V44','M28 20H44M28 28H40M11 37H61']
};
const aliases={join:'split',invite:'split',companies:'report',receipts:'receipt',gift:'rewards',voucher:'wallet',discount:'rewards',upload:'scan',account:'profile',inbox:'signal',notifications:'signal',preferences:'signal'};
export function Mark({kind,small=false}){
  const Symbol=marks[kind]||ReceiptText;
  if(small)return <Symbol size={20} aria-hidden="true" className="motion-symbol"/>;
  const family=motionFamilies[kind]||'default';
  const scene=aliases[kind]||(family==='secure'?'secure':kind);
  const paths=scenes[scene];
  if(!Array.isArray(paths))return <Symbol aria-hidden="true" className="motion-mark" color="var(--action)"/>;
  return <svg viewBox="0 0 72 64" aria-hidden="true" className="motion-mark" data-motion={family} data-scene={scene} key={kind}
    stroke="var(--action)" strokeWidth="3.3" strokeLinejoin="round" strokeLinecap="round" fill="none">
    <path d={paths[0]} className="form-base" fill={scene==='home'?'var(--action)':'var(--soft)'}/>
    <path d={paths[1]} className="form-layer" fill={scene==='home'?'var(--tint)':'none'}/>
    <path d={paths[2]} className="form-line" pathLength="1"/>
  </svg>
}
export function ScreenMark({kind}){
  const [,page,child]=window.location.pathname.split('/');
  const type=kind||(page==='expenses'&&child?(child==='new'?'trip':'report'):child&&marks[child]?child:page);
  return Object.hasOwn(marks,type)?<Mark kind={type}/>:null;
}

export function Placeholder(){
  return <span aria-hidden="true" className="motion-placeholder"><i/><i/><i/></span>;
}
