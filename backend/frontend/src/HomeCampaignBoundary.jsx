import React from 'react';
import {t} from './i18n';

// Campaign failure must never remove scanning, receipts or bill access.
export default class HomeCampaignBoundary extends React.Component {
  state={failed:false};
  static getDerivedStateFromError(){return {failed:true};}
  render(){
    return this.state.failed?<section className="home-unavailable" role="status"><p>{t('Merchant campaigns are temporarily unavailable. Your rewards and receipts are unaffected.')}</p><button type="button" onClick={()=>this.setState({failed:false})}>{t('Retry campaigns')}</button></section>:this.props.children;
  }
}
