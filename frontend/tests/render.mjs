import { createServer } from 'vite'
import assert from 'node:assert/strict'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import config from '../vite.config.js'
const server=await createServer({...config,configFile:false,server:{middlewareMode:true},appType:'custom'})
try {
  const { default: App }=await server.ssrLoadModule('/src/App.vue')
  const html=await renderToString(createSSRApp(App))
  for(const text of ['이미지 업로드','의뢰 제출','Hole','Wave','측정 코드'])assert.ok(html.includes(text),text)
  const { default: Editor }=await server.ssrLoadModule('/src/ImageEditor.vue')
  const editor=await renderToString(createSSRApp(Editor,{image:{id:'test',url:'/test.png',width:1024,height:720},modelValue:[{id:'H1',kind:'hole',type:'ellipse',cx:100,cy:200,rx:30,ry:40},{id:'W1',kind:'wave',type:'polyline',points:[[300,100],[310,300]]}]}))
  assert.ok(editor.includes('viewBox="0 0 1024 720"'))
  assert.ok(editor.includes('cx="100"'))
  assert.ok(editor.includes('300,100 310,300'))
  console.log('Vue SSR render passed: request form, source image, original-coordinate annotations.')
} finally { await server.close() }
