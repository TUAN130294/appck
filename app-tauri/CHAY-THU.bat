@echo off
chcp 65001 >nul
title CK Hub - chay thu
cd /d "%~dp0"
setlocal

echo ============================================
echo   CK HUB  -  Bo cong cu phong Chiet khau
echo ============================================
echo Thu muc: %CD%
echo.

REM --- Tim thu muc tessdata CO GOI TIENG VIET ---
REM Ban cai Tesseract mac dinh khong kem 'vie', nen phai do nhieu cho.
set "TD="
if exist "%TESSDATA_PREFIX%\vie.traineddata" set "TD=%TESSDATA_PREFIX%"
if not defined TD if exist "%LOCALAPPDATA%\tessdata\vie.traineddata" set "TD=%LOCALAPPDATA%\tessdata"
if not defined TD if exist "C:\Program Files\Tesseract-OCR\tessdata\vie.traineddata" set "TD=C:\Program Files\Tesseract-OCR\tessdata"

if defined TD (
  set "TESSDATA_PREFIX=%TD%"
  echo [OK]    Goi tieng Viet: %TD%
) else (
  echo [THIEU] Khong tim thay vie.traineddata - OCR tieng Viet se sai dau.
  echo         Chay ONE-TIME-CAI-TIENG-VIET.bat de tai ve.
  if exist "C:\Program Files\Tesseract-OCR\tessdata" set "TESSDATA_PREFIX=C:\Program Files\Tesseract-OCR\tessdata"
)
echo.

REM Neu chu qua to/nho hoac mat nua ben phai man hinh, bo REM o dong duoi:
REM set WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--force-device-scale-factor=1

REM Uu tien ban release: nhe hon, khoi dong nhanh hon ban debug.
set "EXE=src-tauri\target\release\ck-hub.exe"
if not exist "%EXE%" set "EXE=src-tauri\target\debug\ck-hub.exe"
if exist "%EXE%" (
  echo Dang mo app...
  echo.
  "%EXE%"
) else (
  echo Chua co ban build. Dang build lan dau, mat vai phut...
  echo.
  call npx tauri dev
)

echo.
echo App da dong.
echo.
echo MEO: keo tha file PDF thang len ck-hub.exe de mo nhanh,
echo      hoac chay:  ck-hub.exe "duong\dan.pdf" --hang="Apple,LG"
pause
