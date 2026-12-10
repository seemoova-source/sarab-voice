param([string]$kind = "done", [string]$detail = "")
Add-Type -AssemblyName PresentationFramework
$title = "Sarab - سَراب"
switch ($kind) {
  "done"  { $text = "تم التثبيت بنجاح.`n`nدوس دلوقت على run.bat لتشغيل البرنامج.`nأول تشغيل هينزّل الموديل (حوالي 5.6 جيجا) مرة واحدة." }
  "nopy"  { $text = "مفيش بايثون على الجهاز.`n`nنزّل Python 3.12 من python.org، وأثناء التثبيت علّم على Add python.exe to PATH، وبعدين شغّل install.bat تاني." }
  "badpy" { $text = "نسخة بايثون عندك ($detail) مش مدعومة.`n`nالبرنامج محتاج Python 3.10 لحد 3.13.`nنزّل Python 3.12 من python.org، وعلّم على Add python.exe to PATH وقت التثبيت، وبعدين شغّل install.bat تاني." }
  "venvbusy" { $text = "مش قادر أمسح فولدر .venv القديم.`n`nده معناه إن البرنامج أو نافذة سودة لسه مفتوحة.`nاقفل أي نافذة سودة أو برنامج سَراب مفتوح، وبعدين شغّل install.bat تاني." }
  "error" { $text = "حصل خطأ في التثبيت عند الخطوة: $detail`n`nالملف install-log.txt فيه التفاصيل كاملة، وهو جنب install.bat.`nابعت الملف ده لحمدي على واتساب." }
  default { $text = $detail }
}
[System.Windows.MessageBox]::Show($text, $title, "OK", "Information") | Out-Null
