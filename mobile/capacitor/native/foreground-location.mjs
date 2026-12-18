// Foreground, one-shot location only. No background tracking.
export function makeLocation(plugin, precise=false){
  return {getCurrentPosition(success,fail,options={}){
    (async()=>{
      let p=await plugin.checkPermissions();
      if(p.location!=='granted'&&(precise||p.coarseLocation!=='granted')){
        p=await plugin.requestPermissions({permissions:precise?['location']:['coarseLocation']});
      }
      if(p.location!=='granted'&&p.coarseLocation!=='granted')throw Error('Location permission not granted');
      const pos=await plugin.getCurrentPosition({...options,enableHighAccuracy:precise&&p.location==='granted'});
      if(!Number.isFinite(pos?.coords?.latitude)||!Number.isFinite(pos?.coords?.longitude))throw Error('Location unavailable');
      return pos;
    })().then(success,fail);
  }};
}
