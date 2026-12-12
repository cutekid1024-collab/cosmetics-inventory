# 화장품 재고 관리 시스템 (Streamlit + TiDB Cloud)

TiDB Cloud(MySQL 호환, `pymysql`)와 연동하여 화장품 상품(`products`) 및 입출고 이력(`stock_logs`)을 관리하는 Streamlit 웹 애플리케이션입니다.

## 1. 파일 구성

- `app.py`: Streamlit 한국어 UI (조회/검색, 이력 조회, 등록, 수정, 삭제 확인)
- `db.py`: TiDB Cloud 연결(`os.getenv` / `st.secrets`), LEFT JOIN 조회 및 트랜잭션 CRUD
- `validators.py`: 필수값/음수/0 입력 유효성 검증
- `schema.sql`: `products`, `stock_logs` 테이블 생성 SQL
- `requirements.txt`: 필수 Python 패키지 목록
- `.env.example` / `.streamlit/secrets.toml.example`: 접속 정보 설정 예시

## 2. 로컬 실행 방법

### 1) 패키지 설치
```bash
pip install -r requirements.txt
```

### 2) TiDB Cloud 접속 정보 설정 (택 1)

**방법 A: `.env` (환경변수) 사용**
`.env.example`을 `.env`로 복사한 뒤 실제 TiDB Cloud 접속 정보를 입력합니다.
```env
TIDB_HOST=gateway01.ap-northeast-1.prod.aws.tidbcloud.com
TIDB_PORT=4000
TIDB_USER=your_tidb_user
TIDB_PASSWORD=your_tidb_password
TIDB_DATABASE=cosmetics_db
TIDB_SSL_ENABLED=true
```

**방법 B: `.streamlit/secrets.toml` (`st.secrets`) 사용**
`.streamlit/secrets.toml.example`을 `.streamlit/secrets.toml`로 복사한 뒤 실제 값을 입력합니다.
```toml
[tidb]
host = "gateway01.ap-northeast-1.prod.aws.tidbcloud.com"
port = 4000
user = "your_tidb_user"
password = "your_tidb_password"
database = "cosmetics_db"
ssl_enabled = true
```

### 3) 테이블 생성
TiDB Cloud SQL Editor에서 `schema.sql`을 실행하거나, 앱 실행 후 왼쪽 사이드바의 **🛠️ 테이블 초기화 (CREATE TABLE)** 버튼을 클릭합니다.

### 4) Streamlit 실행
```bash
streamlit run app.py
```
