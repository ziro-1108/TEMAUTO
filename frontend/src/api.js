export async function api(path, options={}) {
  const response = await fetch('/api'+path, {...options, headers:{...(options.body instanceof FormData?{}:{'Content-Type':'application/json'}),...options.headers}})
  const data = await response.json().catch(()=>({detail:'서버 응답을 읽을 수 없어.'}))
  if (!response.ok) throw new Error(typeof data.detail==='string'?data.detail:Array.isArray(data.detail)?data.detail.map(e=>e.msg).join(' / '):'요청을 처리하지 못했어.')
  return data
}
export const send=(path,body,method='POST')=>api(path,{method,body:JSON.stringify(body)})
export function saveFile(name,content,type='application/json') {
  const url=URL.createObjectURL(new Blob([content],{type})),a=document.createElement('a')
  a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)
}
