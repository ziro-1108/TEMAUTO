# TEM MAESTRO — FastAPI + Vue 3 + MySQL

의뢰자가 TEM 이미지를 업로드하고 Hole·Wave를 표시한 뒤 측정 설명과 함께 제출하는 애플리케이션입니다. 제출된 원본·표식·설명을 코드 생성 작업에 전달하고, 생성 상태와 Python 코드를 웹에서 확인합니다.

## 바로 화면 확인하기

`PREVIEW.cmd`는 이미 설치된 Python 환경으로 로컬 웹 미리보기를 실행합니다. 열 주소는 http://127.0.0.1:8877/?preview=1 입니다. 이 주소에서는 합성 예제를 자동으로 불러옵니다.

미리보기 데이터는 `preview-data/`의 별도 SQLite에 저장하고 화면에 미리보기 모드를 표시합니다. 운영용 MySQL·Docker 설정은 변경하지 않습니다. 이미지 업로드, 표식 편집, 의뢰 제출, 기준 OpenCV 시험을 사용할 수 있습니다. 코드 생성은 기본 Codex 대기 방식이며 LLM API를 자동 호출하지 않습니다.

미리보기 의뢰를 Codex 도구로 처리할 때는 `DATABASE_URL`을 `preview-data/preview.sqlite`의 절대 경로를 사용한 SQLite URL로, `STORAGE_DIR`을 `preview-data/files`의 절대 경로로 설정한 뒤 `backend`에서 도구를 실행하세요.

## 실행

Docker Desktop을 실행한 상태에서 프로젝트 루트의 `START_DOCKER.cmd`를 실행하거나 아래 명령을 사용합니다.

```powershell
Copy-Item .env.example .env
docker compose up --build -d
```

화면: http://127.0.0.1:8000  
API 문서: http://127.0.0.1:8000/docs

첫 실행은 Node/Python 패키지와 Docker 이미지 다운로드가 필요합니다. 폐쇄망에서는 승인된 패키지 저장소 또는 미리 만든 컨테이너 이미지를 사용하세요. Docker 실행 파일의 존재만으로 Docker 엔진이 실행된 것은 아닙니다.

API 서버가 빌드된 Vue 화면을 함께 제공합니다. MySQL은 Docker 내부에서만 열리므로 PC의 기존 3306 포트와 충돌하지 않습니다. `mysql_data`, `image_data` 볼륨에 DB와 이미지가 보존됩니다. `docker compose down`은 볼륨을 삭제하지 않습니다.

## 화면 사용

1. **이미지 업로드** 또는 **예제 사용**으로 원본을 준비합니다. PNG/JPG/WebP, 최대 40 MB·4,000만 픽셀을 지원합니다.
2. 오른쪽 편집기에서 Hole 타원 또는 다각형을 그리고, Wave를 따라 점을 찍습니다. 다각형·Wave는 Enter 또는 `그리기 완료`로 마무리합니다.
3. 선택 도구로 도형을 이동하고 꼭짓점을 수정합니다. 마우스 휠로 확대·축소하고 이동 도구로 화면을 옮깁니다.
4. 왼쪽에 측정 설명, 기준 Hole, 대상 Wave, 필요하면 nm/px를 입력합니다. `초안 저장` 후 다시 열어 이어서 작성할 수 있습니다.
5. `의뢰 제출`을 누르면 원본 이미지 참조·설명·표식·교정값을 고정한 생성 작업이 만들어집니다. `측정 코드` 탭에서 상태와 결과를 확인합니다.
6. 제출 후 바꾸려면 `수정 의뢰 만들기`를 사용합니다. 기존 의뢰와 코드를 보존하고 새 초안을 만듭니다.

그린 도형은 **탐색 힌트**입니다. 생성 지침은 원본의 명암에서 경계를 검출하도록 요구하며, 사람이 그린 좌표끼리의 거리만 계산하도록 요청하지 않습니다. 원본 픽셀은 편집하지 않고 표식을 별도 JSON으로 저장합니다.

## 코드 생성 모드

### 현재 Codex로 처리 — 기본값

`.env`의 기본값은 `GENERATION_PROVIDER=codex`입니다. 사내 LLM이나 외부 LLM에 연결하지 않습니다. 제출하면 작업이 `awaiting_codex`로 저장됩니다. 화면의 작업 ID를 같은 프로젝트/DB에 접근하는 Codex 대화에 알려주세요.

이 웹페이지는 현재 ChatGPT/Codex 대화를 자동으로 깨우거나 API로 호출하지 않습니다. Codex가 아래 도구로 DB 의뢰를 읽고 코드를 작성한 뒤 게시하는 방식입니다.

```powershell
docker compose exec api python -m app.codex_bridge list
docker compose exec api python -m app.codex_bridge export JOB_ID --out /app/data/codex/JOB_ID
docker compose cp api:/app/data/codex/JOB_ID ./codex_jobs/JOB_ID
```

Codex는 내보낸 `request.json`, `source.png`(또는 원본 확장자), `generation_contract.txt`를 읽고 `measurement.py`를 작성합니다. 코드를 검토한 후 반환합니다.

```powershell
docker compose cp ./codex_jobs/JOB_ID/measurement.py api:/app/data/codex/JOB_ID/measurement.py
docker compose exec api python -m app.codex_bridge publish JOB_ID --code /app/data/codex/JOB_ID/measurement.py
```

`JOB_ID`는 화면의 실제 작업 ID로 바꿉니다. 동일 작업에 이미 게시된 코드는 덮어쓰지 않습니다. 웹은 결과를 주기적으로 조회해 코드를 표시합니다.

### 사내 LLM에 연결되면 제출 후 자동 생성

승인된 사내 LLM이 OpenAI 호환 `POST /chat/completions` 형식을 제공하면 아래 값을 설정합니다. 예시 주소는 가상의 자리표시자입니다.

```dotenv
GENERATION_PROVIDER=openai_compatible
LLM_BASE_URL=https://your-approved-internal-llm.example/v1
LLM_MODEL=your-model-name
LLM_API_KEY=
LLM_VISION=false
```

```powershell
docker compose up -d --force-recreate api worker
```

이때는 **제출 → MySQL 대기열 → Worker → LLM 코드 생성 → 코드 저장 → 웹 표시**까지 자동으로 진행됩니다. 기본 모드에서 이미 제출한 의뢰는 유지되므로 수정 의뢰를 만들어 다시 제출하세요.

- `LLM_VISION=false`: 설명·원본 크기·표식 좌표를 전달합니다. 모델이 이미지를 직접 본 것으로 간주하지 않습니다. 생성 코드가 실행 시 원본 명암을 처리하도록 요구합니다.
- `LLM_VISION=true`: 멀티모달 모델에 최대 한 변 1536 px의 이미지 미리보기도 전달합니다. 좌표 기준은 항상 원본 픽셀입니다. 이미지 전송이 승인된 사내 모델에만 설정하세요.
- 어댑터는 `backend/app/generation.py` 한 곳에 있습니다. 사내 API 형식이 다르면 이 함수의 요청·응답 처리만 수정하면 됩니다.
- TLS 검증을 끄지 않습니다. 사내 인증서가 필요하면 컨테이너의 신뢰 저장소 또는 `SSL_CERT_FILE`로 설정합니다.

LLM 응답은 완성된 Python 소스와 경계 정의·가정·제한 설명을 포함하는 JSON이어야 합니다. 응답 형식이 틀리거나 생성이 실패하면 실패 상태를 표시하고 가짜 코드를 채우지 않습니다. 작업은 DB에 보관되며, 실행 중 Worker가 중단되면 5분 작업 임대가 만료된 후 다시 시도합니다. 실패한 의뢰는 복제해 다시 제출할 수 있습니다.

## 코드 생성과 실행

새로 생성한 코드는 Python 문법·OpenCV 사용·CLI 진입점을 검사한 뒤 다운로드하도록 제공합니다. **이 검사는 안전성이나 측정 정확도의 검증이 아니며, 생성 코드를 웹 서버에서 자동 실행하지 않습니다.** 자동 실행이 필요하면 별도의 격리된 실행 서버와 검증 절차를 붙이는 위치입니다.

화면의 `기준 코드 시험`은 이미 작성된 `backend/app/reference/measure_hole_wave.py`만 실행합니다. 새 설명에 맞춰 생성한 코드의 실행과 구분됩니다.

현재 기준 코드의 경계 정의:

- Hole: 표시 영역 주변의 어두운 내부를 Otsu 이진화와 연결 성분으로 찾아 윤곽 추출.
- Wave: 표시 선의 법선 방향에서 Sobel 기울기를 탐색하고 연속성을 고려해 경계 선택.
- 거리: 검출된 경계 선분 간 최소 유클리드 거리. 교정값이 있으면 nm 변환.

포함된 합성 예제 결과는 **130.426653 px / 10.434132 nm**(0.08 nm/px)입니다. 이는 실제 TEM 정확도 검증 결과가 아닙니다. 밝은 테두리의 바깥쪽 등 다른 물리 경계가 목적이면 측정 설명과 코드에서 정의를 바꿔야 합니다. 16비트 원본 명암, TIFF/DM3/DM4는 이 초기 구현의 지원 범위에 포함되지 않습니다.

## 구조

```mermaid
flowchart TD
  U["Vue 3 의뢰·이미지 편집"] --> A["FastAPI"]
  A --> D["MySQL 의뢰·표식·작업·코드"]
  A --> F["파일 볼륨 원본·결과 이미지"]
  W["코드 생성 Worker"] --> D
  W --> L["설정된 사내 LLM"]
  C["현재 Codex 의뢰 도구"] --> D
  C --> F
```

이미지 바이트는 파일 볼륨에, 이미지 ID·크기·해시·설명·표식·코드·상태는 MySQL에 저장합니다. 원본과 생성 작업의 스냅샷을 연결해 재현성을 유지합니다. 생성 소스는 MySQL `LONGTEXT`, 표식·스냅샷·측정 결과는 `JSON` 컬럼을 사용합니다.

| 구성 | 파일 |
| --- | --- |
| 의뢰 화면 | `frontend/src/App.vue` |
| 이미지 표시·편집 | `frontend/src/ImageEditor.vue` |
| FastAPI API | `backend/app/main.py` |
| MySQL ORM 모델 | `backend/app/db.py` |
| 의뢰 검증·측정 서비스 | `backend/app/schemas.py`, `services.py` |
| 코드 생성 어댑터 | `backend/app/generation.py` |
| 생성 작업 처리 | `backend/app/worker.py` |
| 현재 Codex 입출력 도구 | `backend/app/codex_bridge.py` |
| 컨테이너 실행 | `Dockerfile`, `compose.yaml` |

## Docker 없이 개발

MySQL 8에서 개발용 DB와 전용 사용자를 준비한 뒤 실제 접속 정보를 환경 변수에 넣으세요. 기존 DB의 접속 정보를 임의로 사용하지 않습니다.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DATABASE_URL='mysql+pymysql://USER:PASSWORD@HOST:3306/tem_agent?charset=utf8mb4'
$env:GENERATION_PROVIDER='codex'
.venv\Scripts\python.exe -m uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

URL에 넣는 비밀번호의 예약문자는 URL 인코딩하세요. 위 PowerShell 환경 변수는 현재 창에만 적용됩니다. 별도 창에서 Worker를 실행할 때도 같은 환경 변수를 설정해야 합니다.

```powershell
cd frontend
npm ci
npm run dev
```

Vue 개발 화면은 http://127.0.0.1:5173 입니다. `/api`는 FastAPI 8000 포트로 프록시합니다. 자동 생성 모드에서는 별도 터미널에서 `python -m app.worker`도 실행합니다. `npm run build` 결과를 FastAPI가 서빙하므로 빌드 후에는 Vite 개발 서버 없이 8000 포트로 사용 가능합니다.

현재 작업 공간에서 이미 설치한 Python을 이용하려면 `work/tem-cv-env/Scripts/python.exe`를 지정할 수 있습니다. ZIP에는 가상환경과 `node_modules`를 포함하지 않습니다.

## 검증과 현재 범위

```powershell
cd frontend
npm run build
npm test
npm run test:render
cd ../backend
python -m unittest discover -s tests -v
```

API 테스트는 임시 SQLite를 사용하는 로직 테스트입니다. **실제 서비스의 기본 DB는 MySQL이며, SQLite로 자동 대체하지 않습니다.** MySQL DDL 컴파일을 별도로 검사합니다. LLM 어댑터는 가짜 HTTP 응답으로 요청 형식·코드 저장·실패 처리를 검증하며, 실제 사내 LLM 연결이나 코드 생성 품질을 검증한 것은 아닙니다. 정확한 검증 실행 결과는 `VALIDATION.md`를 참고하세요.

현재 버전은 로컬 검증용 프로토타입으로, 로그인·사용자별 권한·사내 SSO·업로드 할당량·DB 마이그레이션 관리는 포함하지 않습니다. 기본 Docker 설정은 PC의 127.0.0.1에만 공개합니다. 사내 공동 서비스로 운영할 때 인증·권한을 붙이고, 운영 비밀번호와 백업 정책을 적용해야 합니다. 기존 코드 시험은 45초 제한을 적용하지만 별도 자원 격리 서버는 아닙니다.

참고한 공식 문서: [FastAPI 파일 업로드](https://fastapi.tiangolo.com/tutorial/request-files/), [Vue 3 시작하기](https://vuejs.org/guide/quick-start.html), [SQLAlchemy MySQL](https://docs.sqlalchemy.org/en/20/dialects/mysql.html).
