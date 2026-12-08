# Bookpress

PDF와 EPUB을 컴퓨터에서 압축하는 한국어 데스크톱 프로그램입니다. 파일은 외부로 전송하지 않습니다. 처음 열면 **권장 압축**이 선택됩니다.

## 사용 방법

1. Linux에서 프로젝트 폴더의 `./run.sh`를 실행합니다. 설치가 필요한 경우 아래 설치 절차를 따릅니다.
2. 파일을 창에 끌어다 놓거나 **파일 선택**을 누릅니다. PDF와 EPUB을 섞어 여러 권 선택할 수 있습니다.
3. 압축 방식과 저장 위치를 확인하고 **압축 시작**을 누릅니다.
4. 완료된 행을 두 번 클릭하면 결과 파일이 열립니다. 오류 설명은 상태 칸에 마우스를 올려 확인합니다.

기본 저장 위치는 각 원본 폴더입니다. 예를 들어 `여행.epub`은 `여행_recommended.epub`으로 저장됩니다. 이름이 겹치면 ` (2)`부터 번호를 붙입니다. 용량이 줄지 않으면 사본을 만들지 않고 **원본 유지**로 표시합니다. 일괄 작업을 중지하면 현재 파일까지 처리합니다.

## 압축 기준

| 방식 | 명령행 옵션 | PDF 이미지 목표 | EPUB 이미지 긴 변 | JPEG 품질 설정 |
|---|---|---:|---:|---:|
| 무손실 압축 | lossless | 원본 유지 | 원본 유지 | 원본 유지 |
| 낮은 압축 | light | 240 dpi | 3,200 px | 92 |
| **권장 압축** | **recommended** | **160 dpi** | **2,048 px** | **82** |
| 최대 압축 | extreme | 96 dpi | 1,280 px | 58 |

Bookpress의 자체 설정값입니다. JPEG 품질은 인코더에 전달하는 값이며 용량 감소율이나 화질 보존율은 파일마다 달라집니다. 설정은 `bookpress/profiles.py`에서 조정할 수 있습니다.

- **PDF**에서 무손실 모드는 중복 객체를 정리하고 데이터와 글꼴을 압축합니다. 세 가지 손실 모드에서는 컬러와 회색조 이미지도 처리합니다. 본문 텍스트와 벡터를 유지하며 1비트 흑백 스캔은 이미지 재압축에서 제외합니다.
- **EPUB**에서 무손실 모드는 각 항목의 원래 내용을 그대로 두고 ZIP을 다시 압축합니다. 나머지 모드에서는 JPEG, PNG, WebP를 같은 형식으로 최적화합니다. 작은 아이콘, 애니메이션, 색인 색상 이미지, 64 MiB 또는 4,800만 픽셀 초과 이미지 등은 원래 데이터를 유지합니다. 이미지 자체의 가로·세로 크기에 의존하는 책은 축소 후 배치가 달라질 수 있습니다.
- 암호화·전자 서명이 감지된 PDF와 DRM·전자 서명이 감지된 EPUB은 건너뜁니다. 표준 글꼴 난독화가 적용된 EPUB은 해당 글꼴을 그대로 복사합니다.

## 다른 컴퓨터에서 설치

Python 3.11 이상과 PyMuPDF, Pillow, PyQt6를 사용합니다. 이 프로젝트를 내려받은 뒤 압축을 풀고 프로젝트 폴더에서 실행합니다.

**Linux 또는 macOS**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m bookpress
```

**Windows PowerShell**

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m bookpress
```

Linux 실행 스크립트는 프로젝트의 가상 환경, 기본 Python, mise의 Python 순서로 압축 엔진을 찾습니다. PyQt6를 직접 설치하지 않은 경우 사용 가능한 Calibre의 Qt 환경을 활용합니다.

## 명령행

```sh
./run.sh "소설.epub" "연구 자료.pdf"
./run.sh --mode lossless --output-dir ./압축본 "원본.pdf"
./run.sh -m extreme -o ./압축본 "화보.epub"
```

가상 환경에서 `python -m bookpress` 뒤에 같은 옵션을 붙일 수 있습니다. 하나라도 오류가 발생하면 나머지 파일을 처리한 뒤 종료 코드 1을 반환합니다. 테스트는 프로젝트 폴더에서 `python -m unittest discover -s tests -v`로 실행합니다.
