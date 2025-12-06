import sys
import os
import shutil
import requests
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, 
                             QLineEdit, QPushButton, QLabel, QMessageBox)
from PyQt6.QtGui import QPixmap, QFont
from PyQt6.QtCore import Qt, QThread, pyqtSignal
import yt_dlp

# --- [시스템 경로 자동 보정] ---
# 맥의 터미널 환경변수와 GUI 환경변수가 달라서 생기는 문제를 해결합니다.
def fix_environment_paths():
    # 1. 홈브루 및 주요 시스템 경로 목록
    search_paths = [
        '/opt/homebrew/bin',      # Apple Silicon (M1/M2/M3)
        '/usr/local/bin',         # Intel Mac
        '/usr/bin', '/bin',
        '/usr/sbin', '/sbin',
        os.path.expanduser('~/bin')
    ]
    
    # 2. 현재 PATH에 없는 경로가 있으면 추가
    current_path = os.environ.get('PATH', '')
    for p in search_paths:
        if p not in current_path and os.path.isdir(p):
            os.environ['PATH'] += os.pathsep + p
            print(f"경로 추가됨: {p}")

# 앱 시작 전에 경로 보정 실행
fix_environment_paths()

# --- 백그라운드 다운로드 쓰레드 ---
class DownloadThread(QThread):
    progress_signal = pyqtSignal(str)
    finished_signal = pyqtSignal()

    def __init__(self, url):
        super().__init__()
        self.url = url

    def run(self):
        # 1. FFmpeg 위치 찾기 (현재 폴더 -> 시스템 경로 순)
        current_folder = os.path.dirname(os.path.abspath(__file__))
        local_ffmpeg = os.path.join(current_folder, 'ffmpeg')
        
        if os.path.exists(local_ffmpeg):
            ffmpeg_path = local_ffmpeg
        else:
            ffmpeg_path = shutil.which('ffmpeg') # 시스템에서 찾기

        # 2. Node.js 위치 찾기 (시스템 경로에서)
        # "No supported JavaScript runtime" 에러 방지용
        if not shutil.which('node'):
            # shutil이 못 찾으면 강제로 홈브루 경로 확인
            if os.path.exists('/opt/homebrew/bin/node'):
                 os.environ['PATH'] += ':/opt/homebrew/bin'
            elif os.path.exists('/usr/local/bin/node'):
                 os.environ['PATH'] += ':/usr/local/bin'

        # 3. yt-dlp 옵션 설정 (Web 클라이언트 사용)
        ydl_opts = {
            # 화질: 1080p 이하 최고화질 비디오 + 오디오
            'format': 'bestvideo[height<=1080]+bestaudio/best[height<=1080]/best',
            
            # 파일 병합 및 저장
            'merge_output_format': 'mp4',
            'outtmpl': '%(title)s.%(ext)s',
            'noplaylist': True,
            
            # [중요] 안드로이드 모드 제거 (PO Token 에러 해결)
            # 대신 기본 웹 클라이언트를 쓰되, 사용자 에이전트를 설정해 403 방지
            'user_agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            
            # FFmpeg 경로 연결
            'ffmpeg_location': ffmpeg_path,
            
            # 불필요한 로그 숨김
            'quiet': True,
            'no_warnings': True,
        }
        
        try:
            self.progress_signal.emit(f"다운로드 시작...\n(FFmpeg: {'발견됨' if ffmpeg_path else '없음'})")
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([self.url])
            
            self.progress_signal.emit("다운로드 및 변환 완료!")
            self.finished_signal.emit()
            
        except Exception as e:
            # 에러 메시지 정리
            msg = str(e)
            if "HTTP Error 403" in msg:
                msg = "유튜브 접근이 거부되었습니다. (잠시 후 다시 시도하거나 다른 영상을 시도해보세요)"
            elif "ffmpeg" in msg.lower() and "not found" in msg.lower():
                msg = "FFmpeg를 찾을 수 없습니다. (같은 폴더에 ffmpeg 파일을 넣어주세요)"
                
            self.progress_signal.emit(f"오류: {msg}")

# --- 메인 윈도우 클래스 (디자인 동일) ---
class YoutubeApp(QWidget):
    def __init__(self):
        super().__init__()
        self.video_info = None
        self.initUI()

    def initUI(self):
        self.setWindowTitle('유튜브 다운로더 (Mac 정공법)')
        self.setGeometry(300, 300, 500, 600)

        layout = QVBoxLayout()
        layout.setSpacing(20)

        # 입력창 & 조회
        input_layout = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("유튜브 링크 붙여넣기")
        self.url_input.setFixedHeight(40)
        self.search_btn = QPushButton("조회")
        self.search_btn.setFixedWidth(80)
        self.search_btn.setFixedHeight(40)
        self.search_btn.clicked.connect(self.search_video)
        input_layout.addWidget(self.url_input)
        input_layout.addWidget(self.search_btn)
        layout.addLayout(input_layout)

        # 썸네일
        self.thumbnail_label = QLabel()
        self.thumbnail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.thumbnail_label.setMinimumHeight(250)
        self.thumbnail_label.setStyleSheet("background-color: #EEE; border-radius: 10px;")
        self.thumbnail_label.setText("링크 입력 후 '조회' 클릭")
        layout.addWidget(self.thumbnail_label)

        # 제목
        self.title_label = QLabel("-")
        self.title_label.setFont(QFont("Apple SD Gothic Neo", 15, QFont.Weight.Bold))
        self.title_label.setWordWrap(True)
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title_label)

        # 정보
        info_layout = QHBoxLayout()
        self.view_label = QLabel("조회수: -")
        self.like_label = QLabel("좋아요: -")
        self.view_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.like_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(self.view_label)
        info_layout.addWidget(self.like_label)
        layout.addLayout(info_layout)

        # 다운로드 버튼
        self.download_btn = QPushButton("다운로드 시작")
        self.download_btn.setFixedHeight(50)
        self.download_btn.setStyleSheet("background-color: #FF0000; color: white; font-weight: bold; border-radius: 8px;")
        self.download_btn.setEnabled(False)
        self.download_btn.clicked.connect(self.start_download)
        layout.addWidget(self.download_btn)

        # 상태
        self.status_label = QLabel("준비됨")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status_label)
        self.setLayout(layout)

    def search_video(self):
        url = self.url_input.text().strip()
        if not url: return
        self.status_label.setText("정보 확인 중...")
        self.search_btn.setEnabled(False)
        QApplication.processEvents()

        try:
            # 조회 시에는 빠르고 안전한 설정 사용
            ydl_opts = {'quiet': True, 'no_warnings': True}
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
            
            self.video_info = info
            self.title_label.setText(info.get('title', '제목 없음'))
            self.view_label.setText(f"조회수: {info.get('view_count', 0):,}회")
            self.like_label.setText(f"좋아요: {info.get('like_count', 0):,}개")

            thumb = info.get('thumbnail')
            if thumb:
                data = requests.get(thumb).content
                pixmap = QPixmap()
                pixmap.loadFromData(data)
                self.thumbnail_label.setPixmap(pixmap.scaled(self.thumbnail_label.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            
            self.download_btn.setEnabled(True)
            self.status_label.setText("조회 완료")

        except Exception as e:
            self.status_label.setText("조회 실패")
            QMessageBox.critical(self, "에러", f"정보를 못 가져왔습니다.\n{e}")
        finally:
            self.search_btn.setEnabled(True)

    def start_download(self):
        if not self.video_info: return
        self.download_btn.setEnabled(False)
        self.search_btn.setEnabled(False)
        self.url_input.setEnabled(False)

        self.worker = DownloadThread(self.video_info.get('webpage_url'))
        self.worker.progress_signal.connect(self.status_label.setText)
        self.worker.finished_signal.connect(self.done)
        self.worker.start()

    def done(self):
        QMessageBox.information(self, "성공", "다운로드 완료!")
        self.download_btn.setEnabled(True)
        self.search_btn.setEnabled(True)
        self.url_input.setEnabled(True)
        self.status_label.setText("준비됨")

if __name__ == '__main__':
    app = QApplication(sys.argv)
    ex = YoutubeApp()
    ex.show()
    sys.exit(app.exec())
    