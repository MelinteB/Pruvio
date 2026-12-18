// This unlocks an existing authenticated session, never issues one.
export async function verifyBiometric({native,biometric,request,userId,strength,reason}){
 if(!native||!userId)throw Error('Biometric unlock requires an active native session.');
 const availability=await biometric.checkBiometry();
 if(availability.strongBiometryIsAvailable!==true){const error=Error('Strong device biometrics are not available.');error.code=String(availability.code??'unavailable');throw error;}
 await biometric.authenticate({reason,cancelTitle:'Cancel',allowDeviceCredential:false,iosFallbackTitle:'',androidTitle:'Pruvs',androidBiometryStrength:strength});
 const current=await request('/me');
 if(current?.user?.id!==userId)throw Error('Session expired. Sign in again.');
 return true;
}
