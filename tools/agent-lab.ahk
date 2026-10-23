#Requires AutoHotkey v2.0
#SingleInstance Force
; Raccourcis agent-lab — voir autohotkey.com/docs/v2/ pour la syntaxe v2.

; --- configuration (modifiable) ---
HotkeyAdd := "#!a"       ; Win+Alt+A : ajouter depuis l'Explorateur
HotkeyCite := "#!o"      ; Win+Alt+O : ouvrir une citation
HotkeyChat := "#!c"      ; Win+Alt+C : ouvrir le chat Kilo
CopyKeys := "^{Insert}"  ; copie sans interrompre un terminal (pas Ctrl+C)
ClipWaitSeconds := 0.7
TipMs := 3000

LabHome := EnvGet("AGENT_LAB_HOME")
if (LabHome = "")
    LabHome := A_ScriptDir "\.."
LabHome := RTrim(LabHome, "\/")
HelperPy := LabHome "\tools\agentlab_ahk.py"
PythonExe := LabHome "\.venv\Scripts\python.exe"
PythonWExe := LabHome "\.venv\Scripts\pythonw.exe"

if (!FileExist(HelperPy) || !FileExist(PythonExe) || !FileExist(PythonWExe)) {
    Tip("agent-lab incomplet : vérifiez AGENT_LAB_HOME, .venv et tools\agentlab_ahk.py")
    ExitApp
}

Tip(text) {
    ToolTip text
    SetTimer () => ToolTip(), -TipMs
}

ExplorerContext() {
    activeHwnd := WinGetID("A")
    shell := ComObject("Shell.Application")
    hints := []
    selected := []
    for window in shell.Windows {
        try {
            if (window.HWND != activeHwnd)
                continue
            folder := window.Document.Folder
            folderPath := folder.Self.Path
            if (folderPath != "")
                hints.Push(folderPath)
            for item in window.Document.SelectedItems() {
                if (item.IsFolder)
                    continue
                path := item.Path
                if (path != "")
                    selected.Push(path)
            }
        }
    }
    for window in shell.Windows {
        try {
            if (window.HWND = activeHwnd)
                continue
            folder := window.Document.Folder
            folderPath := folder.Self.Path
            if (folderPath != "")
                hints.Push(folderPath)
        }
    }
    return {hints: hints, selected: selected}
}

WriteHandoff(hints, itemsText) {
    dir := EnvGet("LOCALAPPDATA") "\agent-lab\ahk"
    DirCreate dir
    path := dir "\" A_TickCount ".txt"
    lines := ""
    for hint in hints
        lines .= hint "`n"
    lines .= "<<<ITEMS>>>`n" itemsText
    FileAppend lines, path, "UTF-8"
    return path
}

RunHelper(action, handoffPath, visible) {
    exe := visible ? PythonExe : PythonWExe
    cmd := Format('"{1}" -u "{2}" {3} --from-file "{4}"',
        exe, HelperPy, action, handoffPath)
    Run(cmd, LabHome, visible ? "" : "Hide")
}

CaptureSelectionText() {
    saved := ClipboardAll()
    A_Clipboard := ""
    try {
        Send CopyKeys
        if !ClipWait(ClipWaitSeconds) {
            try restored := saved
            catch
                restored := ""
            if (restored != "")
                return restored
        }
        return A_Clipboard
    } finally {
        A_Clipboard := saved
    }
}

AddFromExplorer(*) {
    ctx := ExplorerContext()
    if (ctx.selected.Length = 0) {
        Tip("Aucun fichier sélectionné")
        return
    }
    items := ""
    for path in ctx.selected
        items .= path "`n"
    handoff := WriteHandoff(ctx.hints, RTrim(items, "`n"))
    RunHelper("add", handoff, true)
}

OpenCitation(*) {
    text := CaptureSelectionText()
    if (text = "") {
        Tip("Aucune citation sélectionnée ou copiée")
        return
    }
    ctx := ExplorerContext()
    handoff := WriteHandoff(ctx.hints, text)
    RunHelper("cite", handoff, false)
}

OpenChat(*) {
    ctx := ExplorerContext()
    handoff := WriteHandoff(ctx.hints, "")
    RunHelper("chat", handoff, true)
}

HotIfWinActive "ahk_class CabinetWClass"
Hotkey HotkeyAdd, AddFromExplorer
HotIf
Hotkey HotkeyCite, OpenCitation
Hotkey HotkeyChat, OpenChat
