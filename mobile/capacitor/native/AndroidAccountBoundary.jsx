import React from 'react';
import {getLanguage} from './i18n';

// A native feature failure must not hide the rest of the account.
export default class AndroidAccountBoundary extends React.Component {
  state={failed:false};
  static getDerivedStateFromError(){return {failed:true};}
  componentDidCatch(error,info){
    // Only structural diagnostics; do not log response payloads, user data or tokens.
    console.error('[Pruvs Android Account section]',this.props.section,error?.name,info?.componentStack);
  }
  render(){
    if(!this.state.failed)return this.props.children;
    const ro=getLanguage()==='ro';
    return <div role="alert" className="panel"><p>{ro?'Această secțiune nu este disponibilă momentan.':'This account section is temporarily unavailable.'}</p><button type="button" onClick={()=>this.setState({failed:false})}>{ro?'Reîncearcă':'Retry section'}</button></div>;
  }
}
