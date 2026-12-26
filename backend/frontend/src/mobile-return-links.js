// The state is an opaque identifier, not an authorization credential.
// The app must still prove possession of its original cookie and verifier.
export function appReturnLinks(app,state,android=false){
 if(!['io.pruvs.core','io.pruvs.core.qa'].includes(app)||!/^[0-9a-f]{64}$/.test(state||''))throw Error('Invalid app return');
 const scheme=app+'://auth/complete#'+new URLSearchParams({state});
 const intent='intent://auth/complete?'+new URLSearchParams({state})+'#Intent;scheme='+app+';package='+app+';end';
 return {automatic:scheme,manual:android?intent:scheme};
}
