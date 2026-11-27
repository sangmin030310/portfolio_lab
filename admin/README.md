# V6 개인 AI 작업실

공개 GitHub Pages는 V5와 동일한 디자인과 data.js를 사용합니다. 관리자 작업실은 정적 사이트와 분리된 **개인 PC의 127.0.0.1:8765** 에서 실행됩니다. 외부 공개 서버로 배포하지 마세요. 실제 공개본은 GitHub에 저장됩니다.

## Windows 시작

1. GitHub 저장소 Code → Download ZIP으로 최신 파일을 받고 압축을 풉니다.
2. Python 3.10 이상이 설치되어 있는지 확인합니다.
3. GitHub Settings → Developer settings → Personal access tokens → Fine-grained tokens에서 토큰을 만듭니다.
   - Resource owner: sangmin030310
   - Repository access: Only select repositories → portfolio_lab
   - Repository permissions: Contents → Read and write. Metadata: 자동 Read.
   - 필요한 기간만 설정합니다. 토큰은 공개 저장소, 채팅, HTML에 넣지 않습니다.
4. start_admin.bat 실행. 터미널에서 12자 이상 관리자 비밀번호와 토큰을 입력합니다. 입력은 화면에 표시되지 않습니다. 두 값은 서버 프로세스 메모리에만 유지됩니다.
5. 브라우저가 127.0.0.1:8765 를 엽니다. 관리자 비밀번호로 로그인합니다.
6. Continue with ChatGPT → 공식 OpenAI 인증 화면에서 계정/워크스페이스를 선택하고 ChatGPT 플랜 사용에 동의합니다. 모델 목록이 표시된 뒤 요청합니다. 이 개인 로컬 연동은 OpenAI의 지원 대상과 사용 한도에 따릅니다. 로그인 성공만으로 AI 요청 성공을 보장하지 않습니다.
7. 기록 선택/작성 → 작업 저장(자동 저장도 지원) → AI 수정 제안 → 전후 비교 → 편집기에 반영 → GitHub에 게시 → 공개 변경 확인.
8. Pages 빌드 성공 후 공개 사이트를 새로고침합니다. GitHub 커밋 성공과 Pages 배포 성공은 구별됩니다.

## 저장/복구와 보안

- 공개 기록: GitHub main의 data.js. 게시할 때 현재 파일 SHA를 비교하고 GitHub Contents API의 SHA 검증을 사용합니다. 변경 시 게시를 중단합니다.
- 서버 초안: 사용자 계정의 LOCALAPPDATA/PortfolioLab/draft.json (Linux/macOS는 홈 디렉터리의 .local/share). 다른 PC와 미게시 초안은 동기화되지 않습니다. JSON 백업을 이용하세요.
- 이전 공개 버전: 게시 이력에서 선택해 초안으로 복구하고 확인 후 새 커밋으로 게시합니다. 강제 푸시/기록 삭제 없음.
- OAuth: PKCE, state, nonce, ID 토큰 서명/발급자/대상 검증. 호스트 ID/등록 클라이언트/검증된 subject만 로컬 저장; 액세스/갱신 토큰은 메모리. 프로그램 종료 후 재연결합니다. 다른 계정을 연결하려면 기존 연결을 해제하고 공식 ChatGPT 설정에서 연결을 관리한 뒤 관리자에게 로컬 등록 초기화를 요청하세요.
- GitHub 토큰은 선택한 저장소 하나에 한정하세요. 공개 웹사이트의 방문자는 서버에 접근하지 못합니다. 127.0.0.1 외에 바인딩하거나 포트 포워딩하지 마세요. 로컬 HTTP 사용을 전제로 설계되어 인터넷 호스팅 보안(HTTPS, 외부 인증 등)은 별도 설계가 필요합니다.
- 현재 ChatGPT 대화 내역/기억과 외부 작업실은 자동 동기화되지 않습니다.
- 공식 안내: https://developers.openai.com/siwc/token-sharing-open-source
- 연결 계정/사용량은 ChatGPT 설정에서도 관리할 수 있습니다.

## 검증

테스트 코드는 admin/test_server.py에 있습니다. 실제 GitHub 토큰과 ChatGPT 계정 인증은 사용자가 실행하여 별도로 검증해야 합니다. 운영 중 오류가 발생하면 토큰이나 인증 코드를 공유하지 말고 오류 메시지만 전달하세요.
