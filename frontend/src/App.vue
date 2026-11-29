<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import ImageEditor from './ImageEditor.vue'
import { api, send, saveFile } from './api'
const title=ref('Hole–Wave 최단거리 측정'),description=ref(''),image=ref(null),annotations=ref([]),source=ref(null),target=ref(null),scale=ref(null),current=ref(null),requests=ref([]),health=ref(null),busy=ref(false),error=ref(''),notice=ref(''),job=ref(null),reference=ref(null),tab=ref('code'),savedFingerprint=ref(''),fileInput=ref(null)
let pollTimer, listTimer, loadSerial=0
const locked=computed(()=>current.value&&current.value.state!=='draft')
const holes=computed(()=>annotations.value.filter(s=>s.kind==='hole'))
const waves=computed(()=>annotations.value.filter(s=>s.kind==='wave'))
const canSubmit=computed(()=>image.value&&description.value.trim()&&source.value&&target.value&&!busy.value&&!locked.value)
const fields=()=>({image_id:image.value?.id,title:title.value.trim(),description:description.value.trim(),annotations:annotations.value,source_id:source.value,target_id:target.value,nm_per_pixel:scale.value===''||scale.value===null?null:Number(scale.value)})
const fingerprint=computed(()=>JSON.stringify(fields()))
const dirty=computed(()=>fingerprint.value!==savedFingerprint.value)
const measured=computed(()=>reference.value&&!dirty.value?reference.value.result:null)
const labels={draft:'작성 중',awaiting_codex:'Codex 처리 대기',queued:'생성 대기',generating:'코드 생성 중',code_ready:'코드 생성 완료',failed:'생성 실패',submitted:'제출 완료'}
const stateLabel=computed(()=>labels[job.value?.state||current.value?.state||'draft'])
const saveDisabled=computed(()=>!image.value||!title.value.trim()||busy.value||locked.value)
function normalize(){if(!holes.value.some(s=>s.id===source.value))source.value=holes.value[0]?.id||null;if(!waves.value.some(s=>s.id===target.value))target.value=waves.value[0]?.id||null}
function choose(id){const s=annotations.value.find(s=>s.id===id);if(!locked.value){if(s?.kind==='hole')source.value=id;if(s?.kind==='wave')target.value=id}}
function changeShapes(value){annotations.value=value;normalize()}
async function action(fn){if(busy.value)return;busy.value=true;error.value='';notice.value='';try{await fn()}catch(e){error.value=e.message}finally{busy.value=false}}
async function refreshList(){try{requests.value=(await api('/requests')).items}catch(e){error.value=e.message}}
function apply(data){current.value=data;title.value=data.title;description.value=data.description;image.value=data.image;annotations.value=data.annotations;source.value=data.source_id;target.value=data.target_id;scale.value=data.nm_per_pixel;job.value=data.job;reference.value=data.reference_run;savedFingerprint.value=fingerprint.value;watchJob()}
async function openRequest(id){if(busy.value)return;if(dirty.value&&image.value&&!locked.value&&!window.confirm('저장하지 않은 변경이 있어. 다른 의뢰를 열까?'))return;const serial=++loadSerial;await action(async()=>{const data=await api('/requests/'+id);if(serial===loadSerial)apply(data)})}
function reset(){clearTimeout(pollTimer);loadSerial++;title.value='Hole–Wave 최단거리 측정';description.value='';image.value=null;annotations.value=[];source.value=null;target.value=null;scale.value=null;current.value=null;job.value=null;reference.value=null;error.value='';notice.value='';savedFingerprint.value=fingerprint.value}
function newRequest(){if(busy.value)return;if(dirty.value&&image.value&&!locked.value&&!window.confirm('저장하지 않은 변경이 있어. 새 의뢰를 만들까?'))return;reset()}
async function uploadFile(file){
  if(!file)return
  if(file.size>40*1024*1024)throw new Error('이미지는 40 MB 이하로 올려줘.')
  const form=new FormData();form.append('file',file)
  image.value=await api('/images',{method:'POST',body:form});annotations.value=[];source.value=null;target.value=null;reference.value=null
}
async function upload(event){const file=event.target.files?.[0];await action(()=>uploadFile(file));event.target.value=''}
async function sample(){await action(async()=>{const [img,req]=await Promise.all([fetch('/sample/synthetic_tem.png'),fetch('/sample/request.json').then(r=>r.json())]);if(!img.ok)throw new Error('예제 이미지를 읽지 못했어.');await uploadFile(new File([await img.blob()],'synthetic_tem.png',{type:'image/png'}));annotations.value=req.annotations;description.value=req.description;source.value=req.measurement.source_id;target.value=req.measurement.target_id;scale.value=req.calibration.nm_per_pixel;notice.value='합성 예제야. 실제 TEM 정확도 검증용 데이터는 아니야.'})}
async function saveInternal(){
  const payload=fields()
  const data=current.value?await send('/requests/'+current.value.id,{...payload,version:current.value.version},'PATCH'):await send('/requests',payload)
  apply(data);await refreshList();return data
}
async function save(){await action(async()=>{await saveInternal();notice.value='의뢰를 저장했어. 이어서 편집할 수 있어.'})}
async function submit(){await action(async()=>{const data=await saveInternal();job.value=await send('/requests/'+data.id+'/submit',{version:data.version});current.value.state='submitted';notice.value=job.value.state==='awaiting_codex'?'접수했어. 이 Codex 대화에 아래 작업 ID를 알려줘.':'접수했어. 작업 서버가 설명과 표식을 바탕으로 코드를 생성해.';watchJob();await refreshList()})}
function watchJob(){clearTimeout(pollTimer);const id=job.value?.id;if(!id||!['awaiting_codex','queued','generating'].includes(job.value.state))return;pollTimer=setTimeout(async()=>{try{const data=await api('/jobs/'+id);if(job.value?.id!==id)return;job.value=data;if(data.state==='code_ready'){notice.value='측정 코드가 생성됐어. 코드와 경계 정의를 확인해줘.';await refreshList()}}catch(e){if(job.value?.id===id)error.value=e.message}finally{if(job.value?.id===id)watchJob()}},2500)}
async function cloneRequest(){await action(async()=>{apply(await send('/requests/'+current.value.id+'/clone',{}));await refreshList();notice.value='이전 의뢰를 보존하고 수정용 의뢰를 만들었어.'})}
async function testReference(){await action(async()=>{let data=current.value;if(!locked.value)data=await saveInternal();reference.value=await send('/requests/'+data.id+'/reference-test',{});tab.value='result';notice.value='포함된 Hole–Wave 기준 코드의 실행 결과야. 새로 생성된 코드를 실행한 결과는 아니야.'})}
async function exportRequest(){await action(async()=>{let data=current.value;if(!locked.value)data=await saveInternal();const spec=await api('/requests/'+data.id+'/export');saveFile('request.json',JSON.stringify(spec,null,2))})}
onMounted(async()=>{savedFingerprint.value=fingerprint.value;try{health.value=await api('/health');await refreshList();if(health.value.database==='sqlite'&&new URLSearchParams(window.location.search).get('preview')==='1')await sample()}catch(e){error.value='서버에 연결하지 못했어. FastAPI와 MySQL 실행 상태를 확인해줘. '+e.message}listTimer=setInterval(refreshList,20000)})
onUnmounted(()=>{clearTimeout(pollTimer);clearInterval(listTimer)})
</script>

<template>
  <div class="app-shell">
    <aside class="sidebar">
      <a class="brand" href="/" aria-label="TEM MAESTRO 홈"><span class="brand-mark">M</span><span>TEM <b>MAESTRO</b><small>MEASUREMENT WORKSPACE</small></span></a>
      <button class="new-request" :disabled="busy" @click="newRequest"><span>＋</span> 새 측정 의뢰</button>
      <div class="sidebar-heading"><span>의뢰 목록</span><button title="목록 새로고침" @click="refreshList">↻</button></div>
      <nav class="request-list" aria-label="의뢰 목록"><button v-for="r in requests" :key="r.id" :class="{chosen:current?.id===r.id}" :disabled="busy" @click="openRequest(r.id)"><strong>{{r.title}}</strong><span>{{labels[r.job?.state||r.state]||r.state}}</span><small>{{new Date(r.updated_at).toLocaleDateString('ko-KR')}}</small></button><p v-if="!requests.length" class="no-requests">첫 측정 의뢰를 만들어보세요.</p></nav>
      <div class="sidebar-bottom"><span :class="['connection-dot',{online:health}]"></span>{{health?'서버 연결됨':'연결 확인 중'}}<small>원본 이미지와 측정 의도를 함께</small></div>
    </aside>
    <main>
      <header class="topbar"><span>측정 자동화 <span class="breadcrumb">/</span> 의뢰 작업 공간</span><span class="version">TEM ANALYSIS</span></header>
      <div class="main-content">
        <div v-if="health?.database==='sqlite'" class="alert notice" role="status">미리보기 모드 · 별도 SQLite 저장소를 사용합니다. 운영용 MySQL 설정은 유지됩니다.</div>
        <section class="page-heading"><div><p class="eyebrow">FROM IMAGE TO MEASUREMENT CODE</p><h1>측정 의도를 그려주세요.</h1><p>이미지에 대상을 표시하고 설명하면, 그 의도를 측정 코드로 연결합니다.</p></div><span :class="['status-badge',job?.state]">{{stateLabel}}</span></section>
        <div class="workflow"><div :class="{done:image}"><span>1</span>이미지 준비</div><i></i><div :class="{done:annotations.length&&description}"><span>2</span>대상 표시와 설명</div><i></i><div :class="{done:job}"><span>3</span>제출하고 코드 확인</div></div>
        <div v-if="error" class="alert error" role="alert">{{error}}<button @click="error=''" aria-label="오류 닫기">×</button></div>
        <div v-if="notice" class="alert notice" role="status">{{notice}}</div>
        <section class="workspace-card">
          <div class="composer">
            <div class="section-heading"><h2>측정 의뢰</h2><span>{{locked?'제출 내용 고정':dirty&&image?'저장 전 변경':'초안'}}</span></div>
            <label>의뢰 제목<input v-model="title" maxlength="200" :disabled="locked||busy" placeholder="예: Hole–Wave 최단거리 측정"></label>
            <div class="upload-row"><button :disabled="locked||busy" @click="fileInput.click()">{{image?'이미지 변경':'이미지 업로드'}}</button><button class="text-button" :disabled="locked||busy" @click="sample">예제 사용</button><input ref="fileInput" type="file" accept="image/png,image/jpeg,image/webp" hidden @change="upload"></div>
            <div v-if="image" class="image-meta"><strong>{{image.name}}</strong><span>{{image.width}} × {{image.height}} px · 원본 보존</span></div>
            <label class="description-label">어떻게 측정할까요?<textarea v-model="description" :disabled="locked||busy" maxlength="20000" placeholder="예: Hole에서 Wave까지 최소 거리를 재줘. 그린 선은 탐색 힌트이고, 원본의 명암 변화로 실제 경계를 검출해줘." rows="6"></textarea></label>
            <p class="field-help">그림은 위치를 알려주는 힌트입니다. 실제 경계는 원본 이미지의 명암에서 찾도록 코드를 만듭니다.</p>
            <div class="target-grid"><label><span class="dot hole-dot"></span> 기준 Hole<select v-model="source" :disabled="locked||busy"><option :value="null">Hole을 그려주세요</option><option v-for="s in holes" :key="s.id" :value="s.id">{{s.id}}</option></select></label><label><span class="dot wave-dot"></span> 대상 Wave<select v-model="target" :disabled="locked||busy"><option :value="null">Wave를 그려주세요</option><option v-for="s in waves" :key="s.id" :value="s.id">{{s.id}}</option></select></label></div>
            <label>픽셀 크기 <span class="optional">선택</span><div class="unit-input"><input v-model="scale" type="number" min="0.000000001" step="any" :disabled="locked||busy" placeholder="없으면 px로 측정"><span>nm / px</span></div></label>
            <div class="form-actions" v-if="!locked"><button class="secondary" :disabled="saveDisabled" @click="save">초안 저장</button><button class="primary" :disabled="!canSubmit" @click="submit">{{busy?'처리 중…':'의뢰 제출'}}</button></div>
            <button v-else class="primary full" :disabled="busy" @click="cloneRequest">수정 의뢰 만들기</button>
            <p class="submission-note">{{health?.automatic_generation?'제출 후 작업 서버가 측정 코드를 자동 생성합니다.':'현재는 Codex 의뢰 모드입니다. 제출 후 이 대화에 작업 ID를 알려주세요.'}}</p>
          </div>
          <div class="image-column"><div class="image-heading"><h2>이미지 편집</h2><span><b class="legend-hole">Hole</b><b class="legend-wave">Wave</b><small>{{annotations.length}}개 표식</small></span></div><ImageEditor :image="image" :model-value="annotations" :readonly="!!locked||busy" :detected="measured" @update:model-value="changeShapes" @choose="choose"/></div>
        </section>
        <section class="output-card"><div class="output-header"><div class="tabs" role="tablist"><button :class="{active:tab==='code'}" @click="tab='code'">측정 코드</button><button :class="{active:tab==='result'}" @click="tab='result'">기준 코드 시험</button><button :class="{active:tab==='request'}" @click="tab='request'">의뢰 정보</button></div><span class="output-hint">{{job?.state==='code_ready'?'코드 생성 완료 · 실행 전 검토':'그림 + 설명 + 원본 이미지'}}</span></div>
          <div v-if="tab==='code'" class="output-body">
            <div v-if="job?.code"><div class="code-summary"><div><h3>측정 코드가 준비됐어요</h3><p>{{job.notes}}</p></div><a class="primary button-link" :href="'/api/jobs/'+job.id+'/code'">Python 다운로드</a></div><pre class="code-block"><code>{{job.code}}</code></pre><p class="field-help">문법 확인을 통과한 코드입니다. 생성 코드의 실행과 측정 정확도 검증은 별도이며, 여기서 자동 실행하지 않습니다.</p></div>
            <div v-else class="empty-output"><div class="code-symbol">&lt;/&gt;</div><div><h3>{{job?.state==='failed'?'코드를 생성하지 못했어요':job?'의뢰가 접수됐어요':'표시한 의도가 측정 코드가 됩니다'}}</h3><p>{{job?.error||(job?.state==='awaiting_codex'?'아래 작업 ID를 이 Codex 대화에 전달해주세요. 같은 DB의 의뢰를 읽고 코드를 작성합니다.':job?'측정 설명과 이미지 표식을 바탕으로 코드를 만드는 중입니다.':'Hole·Wave를 표시하고 측정 방법을 설명한 뒤 제출해주세요.')}}</p><code v-if="job" class="job-id">{{job.id}}</code></div></div>
          </div>
          <div v-if="tab==='result'" class="output-body"><div class="code-summary"><div><h3>Hole–Wave 명암 검출 시험</h3><p>포함된 OpenCV 기준 코드를 실행합니다. 새 설명에 따라 생성한 코드의 실행 결과는 아닙니다.</p></div><button class="secondary" :disabled="busy||!image||!source||!target||!description.trim()" @click="testReference">{{busy?'검출 중…':'기준 코드로 시험'}}</button></div><div v-if="measured?.status==='succeeded'" class="measurement-result"><div><span>검출 경계 간 최단거리</span><strong>{{(measured.distance_nm??measured.distance_px).toFixed(3)}} <small>{{measured.distance_nm===null?'px':'nm'}}</small></strong><p>{{measured.distance_px.toFixed(3)}} px · 원본 명암 기반 검출</p><a :href="reference.overlay_url" target="_blank" rel="noopener">결과 이미지 열기</a></div><p>Hole: 어두운 내부의 Otsu 경계<br>Wave: 연속적인 명암 기울기 경계<br><br>실제 TEM에서는 이 경계가 측정하려는 물리 경계와 일치하는지 확인해주세요.</p></div><p v-else-if="measured?.status==='failed'" class="alert error">{{measured.error}}</p><p v-else class="field-help">이미지와 표식을 준비하면 검출 경계와 최소 거리 선분을 위 편집 화면에서 확인할 수 있어요.</p></div>
          <div v-if="tab==='request'" class="output-body"><div class="code-summary"><div><h3>원본과 연결된 의뢰 정보</h3><p>표식은 원본 이미지의 픽셀 좌표로 저장합니다. 제출한 의뢰와 생성 코드는 연결되어 보관됩니다.</p></div><button class="secondary" :disabled="!image||busy" @click="exportRequest">의뢰 JSON</button></div><pre class="request-json">{{JSON.stringify(fields(),null,2)}}</pre></div>
        </section>
        <footer>이미지는 원본 그대로, 의도는 표식과 설명으로. <span>TEM MAESTRO · Prototype</span></footer>
      </div>
    </main>
  </div>
</template>
