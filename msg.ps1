param([string]$kind = "done", [string]$detail = "")
Add-Type -AssemblyName PresentationFramework
$title = "Sarab - سَراب"
switch ($kind) {
  "done"  { $text = "تم التثبيت بنجاح.`n`nدوس دلوقت على run.bat لتشغيل البرنامج.`nأول تشغيل هينزّل الموديل (حوالي 5.6 جيجا) مرة واحدة." }
  "nopy"  { $text = "مفيش بايثون على الجهاز.`n`nنزّل Python 3.11 من python.org، وأثناء التثبيت علّم على Add python.exe to PATH، وبعدين شغّل install.bat تاني." }
  "error" { $text = "حصل خطأ في التثبيت عند: $detail`n`nابعت الصورة دي لحمدي على واتساب." }
  default { $text = $detail }
}
[System.Windows.MessageBox]::Show($text, $title, "OK", "Information") | Out-Null
