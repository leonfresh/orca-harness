@echo off
REM Orch Lab builder launcher. The director runs this instead of qwen-exec.cmd:
REM   builder-run.cmd .orchestrator\task-N.md
REM It opens ONE visible Windows Terminal tab (title qwen-hyper . <job-id>), runs the
REM builder inside it, then prints the report, the trace and this run's shots back to
REM the director exactly like qwen-exec did. The run itself never enters this console.
setlocal
if "%~1"=="" (
  echo Usage: builder-run ^<task-file^>
  exit /b 2
)
python "%~dp0builder_run.py" "%~1" "%CD%"
exit /b %ERRORLEVEL%
