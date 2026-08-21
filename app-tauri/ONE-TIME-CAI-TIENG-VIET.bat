@echo off
chcp 65001 >nul
title Tai goi tieng Viet cho Tesseract
echo Tai vie.traineddata ve %LOCALAPPDATA%\tessdata ...
echo (Chi can chay MOT LAN. Khong can quyen admin.)
echo.
if not exist "%LOCALAPPDATA%\tessdata" mkdir "%LOCALAPPDATA%\tessdata"

REM Tesseract can thay ca eng ben canh vie
for %%F in (eng osd) do (
  if not exist "%LOCALAPPDATA%\tessdata\%%F.traineddata" (
    if exist "C:\Program Files\Tesseract-OCR\tessdata\%%F.traineddata" (
      copy /y "C:\Program Files\Tesseract-OCR\tessdata\%%F.traineddata" "%LOCALAPPDATA%\tessdata\" >nul
      echo   da chep %%F.traineddata
    )
  )
)

curl -L -o "%LOCALAPPDATA%\tessdata\vie.traineddata" ^
  "https://github.com/tesseract-ocr/tessdata/raw/main/vie.traineddata"

if exist "%LOCALAPPDATA%\tessdata\vie.traineddata" (
  echo.
  echo [XONG] Da tai xong. Gio chay CHAY-THU.bat duoc roi.
) else (
  echo.
  echo [LOI] Tai that bai - kiem tra mang.
)
pause
