// Foreground, one-shot location only. No background tracking.
export function makeLocation(plugin){
  return {getCurrentPosition(success,fail,options={}){
    (async()=>{
      let p=await plugin.checkPermissions();
      if(p.location!=='granted'&&p.coarseLocation!=='granted'){
        p=await plugin.requestPermissions({permissions:['coarseLocation']});
      }
      if(p.location!=='granted'&&p.coarseLocation!=='granted')throw Error('Location permission not granted');
      const pos=await plugin.getCurrentPosition({...options,enableHighAccuracy:false});
      if(!Number.isFinite(pos?.coords?.latitude)||!Number.isFinite(pos?.coords?.longitude))throw Error('Location unavailable');
      return pos;
    })().then(success,fail);
  }};
}
