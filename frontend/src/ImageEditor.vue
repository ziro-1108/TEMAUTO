<script setup>
import { ref, computed, watch } from 'vue'
import { clone, clamp, nextId, translated, ellipseFrom } from './geometry'
const props=defineProps({image:Object,modelValue:{type:Array,default:()=>[]},readonly:Boolean,detected:Object})
const emit=defineEmits(['update:modelValue','choose'])
const svg=ref(), shapes=ref(clone(props.modelValue)), tool=ref('select'), selected=ref(null), draft=ref([]), hover=ref(null), gesture=ref(null), undoStack=ref([]), redoStack=ref([]), zoom=ref(1), center=ref([0,0]), coords=ref('원본 픽셀 좌표')
watch(()=>props.modelValue,value=>{if(!gesture.value)shapes.value=clone(value)},{deep:true})
watch(()=>props.image?.id,()=>{fit();shapes.value=clone(props.modelValue);selected.value=null;draft.value=[];undoStack.value=[];redoStack.value=[]},{immediate:true})
watch(()=>props.readonly,value=>{if(value){draft.value=[];gesture.value=null;tool.value='select'}})
const viewBox=computed(()=>{const w=(props.image?.width||1024)/zoom.value,h=(props.image?.height||720)/zoom.value;return [center.value[0]-w/2,center.value[1]-h/2,w,h].join(' ')})
const handleSize=computed(()=>(props.image?.width||1024)/120/zoom.value)
const selectedShape=computed(()=>shapes.value.find(s=>s.id===selected.value))
const handles=computed(()=>{const s=selectedShape.value;if(!s)return[];return s.type==='ellipse'?[[s.cx-s.rx,s.cy-s.ry],[s.cx+s.rx,s.cy-s.ry],[s.cx+s.rx,s.cy+s.ry],[s.cx-s.rx,s.cy+s.ry]]:s.points})
const help=computed(()=>props.readonly?'제출된 의뢰야. 수정하려면 ‘수정 의뢰 만들기’를 눌러줘.':({select:'도형을 선택해 이동하거나 꼭짓점을 끌어 수정해.',ellipse:'Hole을 감싸는 타원을 드래그해.',polygon:'Hole 주변을 클릭하고 Enter로 마무리해.',wave:'Wave를 따라 클릭하고 Enter로 마무리해.',pan:'이미지를 드래그해서 이동해.'}[tool.value]))
const points=a=>a.map(p=>p.join(',')).join(' ')
function fit(){zoom.value=1;center.value=[(props.image?.width||1024)/2,(props.image?.height||720)/2]}
function point(e,limited=true){const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.value.getScreenCTM().inverse());return limited?[clamp(p.x,0,props.image.width),clamp(p.y,0,props.image.height)]:[p.x,p.y]}
function record(before=props.modelValue){undoStack.value.push(clone(before));if(undoStack.value.length>50)undoStack.value.shift();redoStack.value=[]}
function commit(value,before=props.modelValue){record(before);shapes.value=clone(value);emit('update:modelValue',clone(value))}
function setTool(value){tool.value=value;draft.value=[];gesture.value=null}
function down(e){
  if(!props.image||e.button!==0)return
  svg.value.focus();const p=point(e)
  if(tool.value==='pan'){gesture.value={type:'pan',start:point(e,false),center:[...center.value]};svg.value.setPointerCapture(e.pointerId);return}
  if(props.readonly)return
  const handle=e.target.dataset.handle, id=e.target.dataset.id
  if(tool.value==='select'){
    if(handle!==undefined&&selectedShape.value){gesture.value={type:'handle',index:Number(handle),before:clone(shapes.value),original:clone(selectedShape.value)};svg.value.setPointerCapture(e.pointerId);return}
    selected.value=id||null
    if(id){emit('choose',id);gesture.value={type:'move',start:p,before:clone(shapes.value),original:clone(selectedShape.value)};svg.value.setPointerCapture(e.pointerId)}
  }else if(tool.value==='ellipse'){gesture.value={type:'ellipse',start:p,current:p};svg.value.setPointerCapture(e.pointerId)}
  else if(tool.value==='polygon'||tool.value==='wave'){if(e.detail<2)draft.value.push(p)}
}
function move(e){
  if(!props.image)return
  const p=point(e);hover.value=p;coords.value=`x ${p[0].toFixed(1)} · y ${p[1].toFixed(1)}`
  const g=gesture.value;if(!g)return
  if(g.type==='pan'){const q=point(e,false);center.value=[center.value[0]+g.start[0]-q[0],center.value[1]+g.start[1]-q[1]];return}
  if(g.type==='ellipse'){g.current=p;return}
  let s=clone(g.original)
  if(g.type==='move')s=translated(s,p[0]-g.start[0],p[1]-g.start[1],props.image.width,props.image.height)
  else if(s.type==='ellipse'){
    const opposite=[[s.cx+s.rx,s.cy+s.ry],[s.cx-s.rx,s.cy+s.ry],[s.cx-s.rx,s.cy-s.ry],[s.cx+s.rx,s.cy-s.ry]][g.index]
    s=ellipseFrom(opposite,p,s.id);s.rx=Math.max(.5,s.rx);s.ry=Math.max(.5,s.ry)
  }else s.points[g.index]=p
  shapes.value=shapes.value.map(x=>x.id===s.id?s:x)
}
function up(e){
  const g=gesture.value;if(!g)return;gesture.value=null
  if(svg.value.hasPointerCapture(e.pointerId))svg.value.releasePointerCapture(e.pointerId)
  if(g.type==='ellipse'){
    const s=ellipseFrom(g.start,g.current,nextId(shapes.value,'hole'))
    if(s.rx>1&&s.ry>1){commit([...shapes.value,s]);selected.value=s.id;emit('choose',s.id);tool.value='select'}
  }else if(g.type==='move'||g.type==='handle'){if(JSON.stringify(g.before)!==JSON.stringify(shapes.value))commit(shapes.value,g.before)}
}
function cancel(){if(gesture.value?.before)shapes.value=clone(gesture.value.before);gesture.value=null;draft.value=[]}
function finish(){const count=tool.value==='polygon'?3:2;if(draft.value.length<count||props.readonly)return;const kind=tool.value==='polygon'?'hole':'wave',s={id:nextId(shapes.value,kind),kind,type:kind==='hole'?'polygon':'polyline',points:clone(draft.value)};commit([...shapes.value,s]);selected.value=s.id;emit('choose',s.id);setTool('select')}
function remove(){if(!selected.value||props.readonly)return;commit(shapes.value.filter(s=>s.id!==selected.value));selected.value=null}
function undo(){if(props.readonly)return;if(draft.value.length){draft.value.pop();return}if(!undoStack.value.length)return;redoStack.value.push(clone(shapes.value));shapes.value=undoStack.value.pop();emit('update:modelValue',clone(shapes.value))}
function redo(){if(props.readonly||!redoStack.value.length)return;undoStack.value.push(clone(shapes.value));shapes.value=redoStack.value.pop();emit('update:modelValue',clone(shapes.value))}
function keyboard(e){if(e.key==='Enter'){e.preventDefault();finish()}if(e.key==='Escape')cancel();if(e.key==='Delete'){e.preventDefault();remove()}if((e.ctrlKey||e.metaKey)&&e.key==='z'){e.preventDefault();e.shiftKey?redo():undo()}}
</script>

<template>
  <section class="editor">
    <div class="editor-toolbar" role="toolbar" aria-label="이미지 표시 도구">
      <button v-for="item in [['select','선택'],['ellipse','Hole 타원'],['polygon','Hole 다각형'],['wave','Wave 선'],['pan','이동']]" :key="item[0]" :class="{active:tool===item[0]}" :aria-pressed="tool===item[0]" :disabled="!image||(readonly&&!['select','pan'].includes(item[0]))" @click="setTool(item[0])">{{item[1]}}</button>
      <span class="toolbar-space"></span><button title="실행 취소" :disabled="readonly||(!undoStack.length&&!draft.length)" @click="undo">↶</button><button title="다시 실행" :disabled="readonly||!redoStack.length" @click="redo">↷</button><button :disabled="readonly||!selected" @click="remove">삭제</button>
    </div>
    <div class="editor-viewport" :class="{'has-image':image}">
      <svg v-if="image" ref="svg" class="image-stage" :viewBox="viewBox" tabindex="0" role="img" aria-label="TEM 이미지와 측정 위치 표시" @pointerdown.prevent="down" @pointermove="move" @pointerup="up" @pointercancel="cancel" @keydown="keyboard" @dblclick.prevent="finish" @wheel.prevent="zoom=clamp(zoom*($event.deltaY<0?1.12:1/1.12),.5,8)">
        <image :href="image.url" x="0" y="0" :width="image.width" :height="image.height" pointer-events="none"/>
        <g v-for="s in shapes" :key="s.id" :class="['annotation',s.kind,{selected:selected===s.id}]">
          <ellipse v-if="s.type==='ellipse'" :cx="s.cx" :cy="s.cy" :rx="s.rx" :ry="s.ry" :data-id="s.id"/>
          <polygon v-else-if="s.type==='polygon'" :points="points(s.points)" :data-id="s.id"/>
          <polyline v-else :points="points(s.points)" :data-id="s.id"/>
          <text :x="s.cx??s.points[0][0]" :y="(s.cy!==undefined?s.cy-s.ry:s.points[0][1])-handleSize" :font-size="handleSize*2.1" pointer-events="none">{{s.id}}</text>
        </g>
        <g v-if="!readonly&&tool==='select'" class="handles"><circle v-for="(p,i) in handles" :key="i" :cx="p[0]" :cy="p[1]" :r="handleSize*.65" :data-handle="i"/></g>
        <ellipse v-if="gesture?.type==='ellipse'" class="draft-shape" v-bind="{cx:(gesture.start[0]+gesture.current[0])/2,cy:(gesture.start[1]+gesture.current[1])/2,rx:Math.abs(gesture.start[0]-gesture.current[0])/2,ry:Math.abs(gesture.start[1]-gesture.current[1])/2}"/>
        <polyline v-if="draft.length" class="draft-shape" :points="points([...draft,...(hover?[hover]:[])])"/>
        <g v-if="detected?.status==='succeeded'" class="detected" pointer-events="none">
          <polygon :points="points(detected.detected.hole_boundary_xy)" class="detected-hole"/>
          <polyline :points="points(detected.detected.wave_boundary_xy)" class="detected-wave"/>
          <line :x1="detected.source_point_xy[0]" :y1="detected.source_point_xy[1]" :x2="detected.target_point_xy[0]" :y2="detected.target_point_xy[1]"/>
        </g>
      </svg>
      <div v-else class="empty-editor"><div class="empty-icon">⊙</div><h3>측정할 이미지를 올려주세요</h3><p>원본 위에 Hole과 Wave의 위치를 표시할 수 있어요.</p><span>PNG · JPG · WebP / 최대 40 MB</span></div>
      <div v-if="draft.length" class="draft-actions"><span>{{draft.length}}개 점</span><button @click="finish">그리기 완료</button><button @click="cancel">취소</button></div>
      <div v-if="image" class="zoom-controls"><button title="축소" @click="zoom=clamp(zoom/1.2,.5,8)">−</button><span>{{Math.round(zoom*100)}}%</span><button title="확대" @click="zoom=clamp(zoom*1.2,.5,8)">+</button><button @click="fit">맞춤</button></div>
    </div>
    <div class="editor-help"><span>{{help}}</span><small>{{coords}}</small></div>
  </section>
</template>
