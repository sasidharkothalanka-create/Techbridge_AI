document.addEventListener("DOMContentLoaded", () => {
 const html = document.getElementById("htmlCode");
 const css = document.getElementById("cssCode");
 const js = document.getElementById("jsCode");
 const frame = document.getElementById("previewFrame");
 function run() {
   const doc = `<!doctype html><html><head><meta charset="utf-8"><style>${css.value}</style></head><body>${html.value}<script>${js.value.replace(/<\/script/gi, "<\\/script")}<\/script></body></html>`;
   frame.srcdoc = doc;
 }
 document.getElementById("runCode").addEventListener("click", run);
 run();
});
