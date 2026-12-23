const area = document.querySelector('#playground');
const status = document.querySelector('#feedback');
const buttons = Array.from(document.querySelectorAll('button[data-share], #burger, #compare'));

async function send(payload) {
  buttons.forEach(button => button.disabled = true);
  status.textContent = 'Saving…';
  try {
    const response = await fetch('/api/v1/workspace/research/playground', {
      method: 'POST',
      headers: {'Content-Type':'application/json','X-Workspace-Context':document.querySelector('meta[name="workspace-context"]').content},
      body: JSON.stringify(payload)
    });
    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.message || error.error?.code || 'Check the selected files and network.');
    }
    location.reload();
  } catch (error) {
    status.textContent = error.message;
    status.scrollIntoView();
    buttons.forEach(button => button.disabled = false);
  }
}
function photo(file) {
  return new Promise((resolve,reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(',')[1]);
    reader.onerror = () => reject(new Error('Unable to read JPEG.'));
    reader.readAsDataURL(file);
  });
}
function selected() {
  return Array.from(document.querySelectorAll('[name=engine]:checked'), x=>x.value);
}
document.querySelector('#burger').onclick = () => send({levels:selected()});
document.querySelector('#compare').onclick = async () => {
  const files = Array.from(document.querySelector('#photos').files);
  if (files.length<4 || files.length>24 || files.some(x=>x.size>8388608) || files.reduce((s,x)=>s+x.size,0)>41943040) {
    status.textContent='Choose 4–24 JPEG files, up to 8 MiB each and 40 MiB total.';
    return;
  }
  try { await send({levels:selected(),photos:await Promise.all(files.map(photo))}); }
  catch(error) {status.textContent=error.message;}
};
for (const button of document.querySelectorAll('[data-share]')) {
  button.onclick = () => {
    if (!button.dataset.share || confirm('Share this model on your trusted Wi-Fi for 15 minutes?')) send({share:button.dataset.share});
  };
}
if (area.dataset.busy==='1') {
  document.querySelector('#burger').disabled=true;
  document.querySelector('#compare').disabled=true;
  setTimeout(()=>location.reload(),8000);
}
