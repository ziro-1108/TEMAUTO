# 검증 기록

검증일: 2026-11-26 (한국 시간)

| 항목 | 결과 | 범위 |
| --- | --- | --- |
| 로컬 웹 미리보기 | 통과 | 실제 HTTP 페이지 및 health 응답 확인, 별도 SQLite 사용 |
| Vue 3 배포 빌드 | 통과 | Vite로 `frontend/dist` 생성 |
| Vue 화면 렌더링 | 통과 | 서버 렌더링으로 의뢰 양식·편집기·원본 픽셀 좌표 도형 확인 |
| 편집 좌표 테스트 | 3개 통과 | 타원·Wave 이동, 이미지 범위 제한, 표식 ID |
| FastAPI 통합 테스트 | 7개 통과 | 업로드·저장·제출·코드 반환·실패 처리·정적 화면 제공 |
| 원본 보존 | 통과 | 업로드 전후 SHA-256 및 반환 바이트 일치 |
| 동시 편집 충돌 방지 | 통과 | 오래된 버전 저장 시 HTTP 409 |
| 중복 제출 방지 | 통과 | 동일 의뢰 제출 시 기존 작업 반환 |
| 제출 내용 보존 | 통과 | 제출 후 편집 차단, 수정 의뢰 복제 |
| 명암 기반 OpenCV 시험 | 통과 | 합성 예제 130.426653 px / 10.434132 nm |
| Codex 입출력 도구 | 통과 | 원본·스냅샷 내보내기 → 코드 게시 → API 조회 |
| 자동 생성 어댑터 | 통과 | HTTP 모의 응답으로 설명·좌표 전달 및 코드 저장 확인 |
| Worker 중단 복구 | 통과 | 만료된 작업 임대를 다시 처리 |
| MySQL 테이블 정의 | 통과 | SQLAlchemy MySQL dialect로 JSON·LONGTEXT·제약 조건 컴파일 |
| Docker Compose 문법 | 통과 | `docker compose config --quiet` |

## 확인하지 못한 부분

- 실제 MySQL 인스턴스 연결 및 동시성: 테스트 DB는 일회용 SQLite이며, 이를 MySQL 실행 검증으로 표시하지 않습니다. 실제 애플리케이션 기본 설정은 MySQL입니다.
- Docker 이미지 전체 빌드·기동: 실행 환경에서 Docker 엔진이 연결되지 않았습니다. Compose 구성 검증까지만 완료했습니다.
- 실제 사내 LLM 추론: 승인된 접속 정보가 없으므로 연결하지 않았습니다. 자동 생성은 설정된 호환 API가 있을 때 동작하며, 기본값은 Codex 의뢰 대기입니다.
- 새 UI의 실제 브라우저 조작: 브라우저 제어 수단이 없어 배포 빌드·Vue 서버 렌더링·좌표 로직·API로 검증했습니다.
- 실제 TEM 측정 정확도: 합성 영상으로만 확인했습니다. 밝은 테두리와 어두운 내부 등 물리 경계 정의를 실제 이미지에서 확인해야 합니다.

## 재현 명령

```powershell
cd frontend
npm ci
npm run build
npm test
npm run test:render
cd ../backend
python -m unittest discover -s tests -v
cd ..
docker compose config --quiet
```

생성한 Python 소스는 문법과 CLI 형식만 확인하며, 자동 실행하거나 정확한 측정 결과라고 보증하지 않습니다. 화면의 기준 코드 시험 결과와 생성 코드의 상태를 분리해 표시합니다.
