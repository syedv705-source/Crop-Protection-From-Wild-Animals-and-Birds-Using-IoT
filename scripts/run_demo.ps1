Write-Host "Starting CropGuard IoT Flask Backend..." -ForegroundColor Green
$backendJob = Start-Process -FilePath "python" -ArgumentList "-m", "backend.app" -PassThru
Start-Sleep -Seconds 3

Write-Host "Running synthetic YOLOv8 detection demo + ESP32 sensor simulation..." -ForegroundColor Cyan
python -m detection.detector --demo --cycles 3
python scripts/simulate_esp32_node.py --cycles 4

Write-Host "Dashboard is live at http://127.0.0.1:5000 (PID $($backendJob.Id))" -ForegroundColor Yellow
