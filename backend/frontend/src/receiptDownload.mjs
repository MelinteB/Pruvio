const formats = {'image/jpeg':'jpg','image/png':'png','image/webp':'webp','application/pdf':'pdf'};

export function receiptFile(blob, original, id) {
  if (!blob?.size) return null;
  let type = blob.type.split(';')[0].toLowerCase();
  if (!type || type === 'application/octet-stream') {
    const ext = original?.split('.').pop().toLowerCase();
    type = Object.keys(formats).find(key => formats[key] === ext || (key==='image/jpeg' && ext==='jpeg'));
  }
  if (!Object.hasOwn(formats,type)) return null;
  const stem = original?.split(/[\\/]/).pop().replace(/\.[^.]*$/, '').replace(/[^\p{L}\p{N} _-]/gu,'_').trim();
  return {blob, type, filename:(stem?.slice(0,100) || 'receipt-'+id)+'.'+formats[type]};
}

export async function saveReceipt({blob, type, filename}) {
  if (globalThis.pruvsReceiptSaver) {
    const data = await new Promise((resolve,reject)=>{
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(',')[1]);
      reader.onerror = reader.onabort = () => reject(new Error('Read failed'));
      reader.readAsDataURL(blob);
    });
    const result = await globalThis.pruvsReceiptSaver.save({type, filename, data});
    return result.saved ? 'saved' : 'cancelled';
  }
  if (globalThis.Capacitor?.getPlatform?.()==='android') throw new Error('Missing receipt saver');
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  try {
    a.href=url;
    a.download=filename;
    document.body.append(a);
    a.click();
    return 'started';
  } finally {
    a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),60000);
  }
}
