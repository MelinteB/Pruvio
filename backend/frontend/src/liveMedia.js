export const stickers = [
  ["Hi wave hello", "👋"],
  ["Laugh fun", "😂"],
  ["Love heart", "❤️"],
  ["Cheers drinks", "🥂"],
  ["Dance party", "💃"],
  ["Wow surprise", "😮"],
  ["Fire hot", "🔥"],
  ["Thanks clap", "👏"],
  ["Coffee", "☕"],
  ["Cool", "😎"],
  ["Kiss", "😘"],
  ["Party celebrate", "🎉"],
  ["Pizza food", "🍕"],
  ["Yes okay", "👍"],
  ["Sad", "😢"],
  ["Music", "🎵"],
  ["Meet handshake", "🤝"],
  ["Rose flower", "🌹"],
  ["Hug", "🤗"],
  ["Wink", "😉"],
];
const asData = (blob) =>
  new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(Error("Could not read the file."));
    reader.readAsDataURL(blob);
  });
export async function makeGif(emoji) {
  const { GIFEncoder, quantize, applyPalette } = await import("gifenc");
  const gif = GIFEncoder(),
    canvas = document.createElement("canvas");
  canvas.width = canvas.height = 144;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  for (let i = 0; i < 14; i++) {
    const phase = (i * Math.PI) / 7;
    ctx.fillStyle = "#eff4ff";
    ctx.fillRect(0, 0, 144, 144);
    ctx.save();
    ctx.translate(72, 73 - 12 * Math.abs(Math.sin(phase)));
    ctx.rotate(0.25 * Math.sin(phase));
    ctx.font = "78px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(emoji, 0, 0);
    ctx.restore();
    const rgba = ctx.getImageData(0, 0, 144, 144).data;
    const palette = quantize(rgba, 64);
    gif.writeFrame(applyPalette(rgba, palette), 144, 144, {
      palette,
      delay: 100,
    });
  }
  gif.finish();
  return asData(new Blob([gif.bytes()], { type: "image/gif" }));
}
export async function picture(file, avatar = false) {
  if (
    !file ||
    file.size > 12000000 ||
    !/^image\/(png|jpeg|webp)$/.test(file.type)
  )
    throw Error("Choose a JPG, WebP or PNG under 12 MB.");
  const img = await createImageBitmap(file);
  try {
    const scale = Math.min(
      1,
      (avatar ? 420 : 1280) / Math.max(img.width, img.height),
    );
    const canvas = document.createElement("canvas");
    canvas.width = img.width * scale;
    canvas.height = img.height * scale;
    canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/jpeg", 0.78);
  } finally {
    img.close();
  }
}

export async function voice(blob) {
  const context = new AudioContext({ sampleRate: 16000 });
  try {
    const track = await context.decodeAudioData(await blob.arrayBuffer());
    const pcm = track.getChannelData(0).subarray(0, 720000);
    const buffer = new ArrayBuffer(44 + pcm.length * 2),
      view = new DataView(buffer);
    const ascii = (offset, s) =>
      [...s].forEach((x, i) => view.setUint8(offset + i, x.charCodeAt(0)));
    const u32 = (i, x) => view.setUint32(i, x, true),
      u16 = (i, x) => view.setUint16(i, x, true);
    ascii(0, "RIFF");
    u32(4, buffer.byteLength - 8);
    ascii(8, "WAVEfmt ");
    u32(16, 16);
    u16(20, 1);
    u16(22, 1);
    u32(24, 16000);
    u32(28, 32000);
    u16(32, 2);
    u16(34, 16);
    ascii(36, "data");
    u32(40, pcm.length * 2);
    pcm.forEach((v, i) =>
      view.setInt16(44 + 2 * i, Math.min(1, Math.max(-1, v)) * 32767, true),
    );
    return asData(new Blob([buffer], { type: "audio/wav" }));
  } finally {
    await context.close();
  }
}
