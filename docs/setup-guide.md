# 설정 안내서 (직접 하실 일)

모든 단계는 **브라우저에서만** 하시면 됩니다. 각 단계 끝의 **📋 준비할 값**은 메모장에 모아 두세요.
비밀값(API 키, 토큰)은 **채팅에 붙여넣지 말고** 6단계에서 GitHub에 직접 입력하세요. 블로그 ID만 Claude에게 알려 주시면 됩니다.

같은 구글 계정으로 1~4단계를 진행하세요.

---

## 1단계. 구글 블로거 블로그 만들기 (5분)

1. https://www.blogger.com 접속 → 구글 계정으로 로그인
2. **새 블로그 만들기** → 블로그 이름 입력 (예: "생활 지원금 가이드")
3. 주소 입력 (예: `money-guide-kr` → `money-guide-kr.blogspot.com`)
4. 만든 뒤 관리 화면 주소창을 보세요. `blogger.com/blog/posts/1234567890123456789` 처럼 나오는 **긴 숫자**가 블로그 ID입니다.
5. (권장) 왼쪽 메뉴 **설정** → "검색 엔진에 표시" 켜기, 언어 "한국어", 시간대 "서울"

📋 준비할 값: **블로그 ID** (숫자)

## 2단계. Gemini API 키 발급 (3분)

1. https://aistudio.google.com 접속 → 로그인 → 약관 동의
2. 왼쪽 **Get API key** → **API 키 만들기**
3. 만들어진 키(`AIza...`)를 복사

⚠️ **결제(빌링)를 연결하지 마세요.** 결제를 연결하지 않으면 무료 한도를 넘어도 요금이 청구되지 않고 그 회차만 건너뜁니다.

📋 준비할 값: **Gemini API 키**

## 3단계. Google Cloud에서 블로거 발행 권한 만들기 (10분)

1. https://console.cloud.google.com 접속 → 상단 프로젝트 선택 → **새 프로젝트** → 이름 `blog-bot` → 만들기
2. 왼쪽 메뉴 **API 및 서비스 → 라이브러리** → "Blogger API v3" 검색 → **사용** 클릭
3. 왼쪽 메뉴 **API 및 서비스 → OAuth 동의 화면** (또는 "Google 인증 플랫폼")
   - **시작하기** → 앱 이름 `blog-bot`, 지원 이메일은 본인 이메일
   - 대상(사용자 유형): **외부**
   - 연락처 이메일: 본인 이메일 → 만들기
4. **대상(Audience)** 메뉴 → 게시 상태에서 **앱 게시 → 프로덕션으로 푸시** 클릭
   - ❗ 이 단계를 빼먹으면 7일마다 인증이 끊겨 발행이 멈춥니다.
   - "인증이 필요하다"는 안내가 나와도 본인만 쓰는 앱이라 인증 없이 그대로 사용 가능합니다.
5. **클라이언트(Clients)** 메뉴 → **클라이언트 만들기**
   - 애플리케이션 유형: **웹 애플리케이션**
   - 승인된 리디렉션 URI에 추가: `https://developers.google.com/oauthplayground`
   - 만들기 → 표시되는 **클라이언트 ID**와 **클라이언트 보안 비밀번호**를 복사

📋 준비할 값: **클라이언트 ID**, **클라이언트 보안 비밀번호**

## 4단계. 발행용 토큰(refresh token) 받기 (5분)

1. https://developers.google.com/oauthplayground 접속
2. 오른쪽 위 **톱니바퀴(⚙)** → **Use your own OAuth credentials** 체크 → 3단계의 클라이언트 ID와 보안 비밀번호 입력 → Close
3. 왼쪽 **Step 1** 아래 입력칸에 `https://www.googleapis.com/auth/blogger` 입력 → **Authorize APIs**
4. 구글 로그인 → "Google에서 확인하지 않은 앱" 경고가 나오면 **고급 → blog-bot(으)로 이동(안전하지 않음)** → **계속/허용**
   (본인이 만든 앱이라 안전합니다)
5. **Step 2**에서 **Exchange authorization code for tokens** 클릭
6. 나타난 **Refresh token** 값(`1//...`)을 복사

📋 준비할 값: **Refresh token**

> 나중에 발행이 "refresh token 만료/폐기" 오류로 멈추면 이 4단계만 다시 하고 6단계의 `BLOGGER_REFRESH_TOKEN` 값을 바꾸세요.

## 5단계. GitHub 가입과 코드 올리기 (10분)

1. https://github.com 에서 회원가입 (무료)
2. Claude에게 "GitHub 가입했어"라고 알려 주세요. Claude가 업로드 도구를 설치한 뒤, 이 창에 아래 명령을 입력하라고 안내합니다.
   ```
   ! gh auth login
   ```
   (질문이 나오면 GitHub.com → HTTPS → Login with a web browser 선택, 화면의 코드를 브라우저에 입력)
3. 로그인이 끝나면 Claude가 **공개 저장소**를 만들고 코드를 올립니다.
   - 공개 저장소여야 GitHub Actions를 시간 제한 없이 무료로 쓸 수 있습니다. 비밀값은 코드에 없고 6단계의 Secrets에만 저장되므로 공개돼도 안전합니다.

## 6단계. 비밀값 입력과 첫 실행 (5분)

1. GitHub의 내 저장소 → **Settings → Secrets and variables → Actions → New repository secret**
2. 아래 5개를 하나씩 추가 (이름은 정확히 그대로)

   | Name | Secret (값) |
   |---|---|
   | `GEMINI_API_KEY` | 2단계 Gemini API 키 |
   | `BLOGGER_CLIENT_ID` | 3단계 클라이언트 ID |
   | `BLOGGER_CLIENT_SECRET` | 3단계 클라이언트 보안 비밀번호 |
   | `BLOGGER_REFRESH_TOKEN` | 4단계 Refresh token |
   | `BLOGGER_BLOG_ID` | 1단계 블로그 ID |

3. 저장소 상단 **Actions** 탭 → (처음이면 "워크플로 사용" 버튼 클릭) → 왼쪽 **publish** → **Run workflow**
4. 2~3분 뒤 초록 체크가 뜨면 블로그에 첫 글이 올라와 있습니다. 이후로는 매일 **오전 8시, 오후 7시**에 자동 발행됩니다.
   (GitHub 사정으로 실행이 수십 분 늦어질 수 있습니다)

## 7단계. 애드센스 신청 (글이 20~30편 쌓인 뒤, 약 2~3주 후)

1. 블로거 관리 화면 왼쪽 **수익** 메뉴 → **애드센스 가입**
2. 실명, 주소, 전화번호 입력 → 사이트 검토 대기 (보통 며칠~몇 주)
3. 승인 후 수익이 10달러를 넘으면 우편으로 PIN이 오고, 100달러가 넘으면 등록한 계좌로 지급됩니다.

승인이 거절되면 이유를 확인한 뒤 글이 더 쌓였을 때 다시 신청할 수 있습니다.

---

## 문제 해결

- **Actions에 빨간 X가 떴어요**: 해당 실행을 클릭 → "Publish one post" 단계 로그의 마지막 ERROR 줄을 Claude에게 보여 주세요.
  - `refresh token 만료/폐기` → 4단계 다시 진행 후 Secret 교체
  - `HTTP 429` → Gemini 무료 한도 초과. 다음 회차에 자동으로 다시 시도합니다.
  - `환경변수 ... 가 없습니다` → 6단계 Secret 이름 철자 확인
- **3회 연속 실패하면** GitHub가 가입 이메일로 실패 알림을 보냅니다.
- **자동 실행이 멈춘 것 같아요**: Actions 탭에서 publish 워크플로가 "disabled"인지 확인하고 **Enable workflow**를 누르세요.
