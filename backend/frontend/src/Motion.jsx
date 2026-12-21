import React,{useId} from 'react';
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
  invitation:['M8 14H64V49H8Z','M8 14L36 34L64 14','M47 6L59 6L59 18M59 6L45 20'],
  contact:['M7 12H65V52H7Z','M15 22H30V40H15Z','M37 24H56M37 32H54M37 40H48'],
  payment:['M7 15H65V49H7Z','M7 25H65M15 39H28','M45 37H55'],
  voucher:['M8 15H64V25Q50 32 64 39V49H8V39Q22 32 8 25Z','M44 15V22M44 28V36M44 42V49','M22 30H35'],
  notification:['M16 43H56L51 36V23Q51 10 36 10Q21 10 21 23V36Z','M28 49Q36 58 44 49','M10 19Q10 10 18 7M54 7Q62 10 62 19'],
  preferences:['M10 15H62M10 32H62M10 49H62','M21 10H30V20H21ZM42 27H51V37H42ZM27 44H36V54H27Z','M15 15H21M51 32H57M36 49H57'],
  companies:['M10 13H31V55H10ZM35 5H62V55H35Z','M4 55H68','M17 23H24M17 34H24M43 16H54M43 27H54M43 38H54'],
  support:['M9 10H63V45H36L22 56V45H9Z','M29 22Q29 15 36 15Q43 15 43 23Q43 27 36 31V34','M36 40H36.1'],
  otp:['M7 19H65V45H7Z','M15 26H24V38H15ZM31 26H40V38H31ZM48 26H57V38H48Z','M28 12H44M28 52H44'],
  reset:['M18 29A18 18 0 1 1 31 48','M18 29L8 21M18 29L24 17','M35 21V36H46'],
  scan:['M20 9H52V55H20Z','M7 20V7H16M56 7H65V20M7 44V57H16M56 57H65V44','M28 20H44M28 28H40M11 37H61']
};
const aliases={join:'invitation',invite:'invitation',receipts:'receipt',gift:'rewards',discount:'rewards',upload:'scan',account:'profile',inbox:'signal',notifications:'notification','account-profile':'profile','account-contact':'contact','account-social':'projects','account-membership':'subscription','account-payments':'payment','account-work':'trip','account-privacy':'secure','account-support':'support',register:'profile',privacy:'secure',login:'secure','account-security':'secure'};
// Individually drawn layered objects: receipt, distribution, archive, report, wallet and identity.
const layered={
 scan:{back:'M19 11H55V54H19Z',base:'M16 8H52V53L46 49L40 53L34 49L28 53L22 49L16 53Z',pieces:[['M7 20V7H19M53 7H65V20M7 44V57H19M53 57H65V44','outline','frame'],['M10 34H62','outline','beam']],line:'M24 19H43M24 26H38M24 43H43'},
 split:{back:'M32 13H40V35H59V39H13V35H32Z',base:'M25 5H47Q52 5 52 10V20Q52 25 47 25H25Q20 25 20 20V10Q20 5 25 5Z',pieces:[['M8 40H20Q24 40 24 44V52Q24 56 20 56H8Q4 56 4 52V44Q4 40 8 40Z','solid','left'],['M30 40H42Q46 40 46 44V52Q46 56 42 56H30Q26 56 26 52V44Q26 40 30 40Z','solid','middle'],['M52 40H64Q68 40 68 44V52Q68 56 64 56H52Q48 56 48 52V44Q48 40 52 40Z','solid','right']],line:'M29 15H43M10 48H18M32 48H40M54 48H62'},
 history:{back:'M24 7H59Q65 7 65 13V36Q65 42 59 42H24Q18 42 18 36V13Q18 7 24 7Z',base:'M14 29H49Q55 29 55 35V55Q55 61 49 61H14Q8 61 8 55V35Q8 29 14 29Z',pieces:[['M19 18H54Q60 18 60 24V45Q60 51 54 51H19Q13 51 13 45V24Q13 18 19 18Z','middle','stack']],line:'M18 39H44M18 46H39M18 53H31'},
 expenses:{back:'M13 8H65V59H8V13Z',base:'M12 5H57Q62 5 62 10V52Q62 57 57 57H12Q7 57 7 52V10Q7 5 12 5Z',pieces:[['M16 39H25V50H16Z','solid','bar1'],['M31 30H40V50H31Z','middle','bar2'],['M46 20H55V50H46Z','solid','bar3']],line:'M15 14H35M15 21H27'},
 wallet:{back:'M23 7H53Q59 7 59 13V33H23Q17 33 17 27V13Q17 7 23 7Z',base:'M12 29H60Q66 29 66 35V54Q66 60 60 60H12Q6 60 6 54V35Q6 29 12 29Z',pieces:[['M17 17H57Q63 17 63 23V40H17Q11 40 11 34V23Q11 17 17 17Z','middle','stack']],front:[['M53 39H66V52H53Q46 52 46 46Q46 39 53 39Z','deep','clasp']],line:'M54 45H54.4'},
 secure:{back:'M36 5L61 15V31Q59 48 36 59Q13 48 11 31V15Z',base:'M36 12L55 20V32Q53 45 36 53Q19 45 17 32V20Z',pieces:[['M29 32V25A7 7 0 0 1 43 25V32','outline','lock'],['M27 32H45V45H27Z','solid','lock']],line:'M36 38V40',lineWhite:true},
 bills:{back:'M16 10H57Q62 10 62 15V38H16Q10 38 10 32V16Q10 10 16 10Z',base:'M12 30H53Q59 30 59 36V55Q59 60 53 60H12Q6 60 6 55V36Q6 30 12 30Z',pieces:[['M14 20H55Q61 20 61 26V45H14Q8 45 8 39V26Q8 20 14 20Z','middle','stack']],line:'M16 40H48M16 48H37'},
 receipt:{back:'M21 7H55V57H21Z',base:'M16 5H42L55 18V58L48 54L40 58L32 54L24 58L16 54Z',pieces:[['M42 5V18H55Z','middle','fold']],line:'M24 26H46M24 34H39M24 43H46'}
};
export function Mark({kind,small=false}){
  const id=useId();
  const Symbol=marks[kind]||ReceiptText;
  if(small)return <Symbol size={20} aria-hidden="true" className="motion-symbol"/>;
  const family=motionFamilies[kind]||'default';
  const scene=aliases[kind]||kind;
  const paths=scenes[scene];
  if(!Array.isArray(paths))return <Symbol aria-hidden="true" className="motion-mark" color="var(--action)"/>;
  const design=layered[scene];
  const solid=['split','history','wallet','bills'].includes(scene);
  const piece=([d,tone,move],i)=><path key={i} d={d} data-piece={move} className={'motion-piece tone-'+tone}
    fill={tone==='solid'?'url(#'+id+'-blue)':tone==='middle'?'var(--motion-mid)':tone==='deep'?'var(--motion-deep)':'none'}
    stroke={tone==='outline'?'var(--action)':'none'}/>;
  return <svg viewBox="0 0 72 64" aria-hidden="true" focusable="false" className="motion-mark" data-motion={family} data-scene={scene} data-layered={design?'true':undefined} key={kind}
    stroke="var(--action)" strokeWidth="2.4" strokeLinejoin="round" strokeLinecap="round" fill="none">
    <defs><linearGradient id={id+'-blue'} x1="0%" y1="0%" x2="100%" y2="100%"><stop stopColor="var(--motion-bright)"/><stop offset="1" stopColor="var(--motion-deep)"/></linearGradient></defs>
    <rect className="motion-plinth" x="3" y="3" width="66" height="58" rx="18" fill="var(--soft)" stroke="none"/>
    {design?<g className="motion-object">
      <path d={design.back} className="motion-back" fill="var(--motion-pale)" stroke="none"/>
      {solid&&scene!=='split'&&design.pieces.map(piece)}
      <path d={design.base} className={'form-base '+(solid?'motion-solid':'motion-paper')} fill={solid?'url(#'+id+'-blue)':'var(--surface)'} stroke={solid?'none':'var(--action)'}/>
      {(!solid||scene==='split')&&design.pieces.map(piece)}
      {design.front?.map(piece)}
      <path d={design.line} className="form-line" pathLength="1" stroke={solid||design.lineWhite?'var(--motion-on-blue)':'var(--action)'}/>
    </g>:<g className="motion-object">
      <path d={paths[0]} className="motion-back" fill="var(--motion-pale)" stroke="none" transform="translate(2 3)"/>
      <path d={paths[0]} className="form-base" fill="var(--surface)"/>
      <path d={paths[1]} className="form-layer"/>
      <path d={paths[2]} className="form-line" pathLength="1"/>
    </g>}
  </svg>
}
export function ScreenMark({kind}){
  const [,page,child]=window.location.pathname.split('/');
  const paper={projects:'peaks',expenses:'case',rewards:kind==='wallet'?'ticket':'coffee',inbox:'mail',bills:'burger',history:'camera',join:'friends',upload:'',account:'',subscription:'ticket'};
  if(paper[page])return <span className={'cutout '+paper[page]} aria-hidden="true"/>;
  const type=kind||(page==='expenses'&&child?(child==='new'?'trip':'report'):page==='bill'?'split':child&&marks[child]?child:page);
  return Object.hasOwn(marks,type)?<Mark kind={type}/>:null;
}

export function Placeholder(){
  return <span aria-hidden="true" className="motion-placeholder"><i/><i/><i/></span>;
}
