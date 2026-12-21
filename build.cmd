@echo off
setlocal
cd /d "%~dp0"
if not exist "%RAPIDJSON_INCLUDE%\rapidjson\document.h" (
  echo Set RAPIDJSON_INCLUDE to the directory containing rapidjson.
  exit /b 2
)
cl /nologo /EHsc /O2 /std:c++20 /utf-8 /MT /I"%RAPIDJSON_INCLUDE%" forge.cpp /Fe:forge.exe
if errorlevel 1 exit /b 1
cl /nologo /EHsc /O2 /std:c++20 /utf-8 /MT /LD surface.cpp clearance.cpp /Fe:surface.dll
if errorlevel 1 exit /b 1
cl /nologo /EHsc /O2 /std:c++20 /utf-8 /MT /LD studio.cpp /Fe:studio.dll
if errorlevel 1 exit /b 1
cl /nologo /EHsc /O2 /std:c++20 /utf-8 /MT /LD finish.cpp /Fe:finish.dll
