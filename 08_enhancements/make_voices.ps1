# Speaks the training phrases with the voices built into Windows. Used by train_wake.py.
param([string]$Out, [string]$PhraseFile)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
  $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Result($operation, $type) {
  $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation)); $task.Wait(); $task.Result
}
$phrases = Get-Content $PhraseFile -Raw -Encoding UTF8 | ConvertFrom-Json
$speaker = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
foreach ($voice in [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices) {
  $language = $voice.Language.Substring(0, 2)
  if ($language -notin 'en', 'fr') { continue }
  $speaker.Voice = $voice
  $name = ($voice.DisplayName -replace 'Microsoft ', '' -replace '\W', '').ToLower()
  $i = 0
  foreach ($p in $phrases) {
    $i++
    if ($p.language -and $p.language -ne $language) { continue }
    $text = [System.Security.SecurityElement]::Escape($p.text)
    $ssml = "<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='$($voice.Language)'><prosody rate='$($p.rate)' pitch='$($p.pitch)'>$text</prosody></speak>"
    $stream = Wait-Result ($speaker.SynthesizeSsmlToStreamAsync($ssml)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
    $reader = New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
    $null = Wait-Result ($reader.LoadAsync([uint32]$stream.Size)) ([uint32])
    $bytes = New-Object byte[] $stream.Size
    $reader.ReadBytes($bytes)
    [IO.File]::WriteAllBytes("$Out\$($p.kind)-$name-$i.wav", $bytes)
  }
  "$name done"
}
