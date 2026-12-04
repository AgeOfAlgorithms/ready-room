# make_shortcut.ps1 - (re)creates the Start-menu shortcut "Ready Room" that starts the hub and its window.
#   powershell -ExecutionPolicy Bypass -File hub\make_shortcut.ps1 [-Python C:\path\to\pythonw.exe]
# Without -Python: a conda env called "hub" if there is one, else the pythonw.exe next to the python on PATH.
# The shortcut carries the same AppUserModelID the window sets (hub.py), so a taskbar pin keeps the app's icon and
# the running window sits on the pinned button. Pin it from the Start menu (right-click > Pin to taskbar).
param([string]$Python = '')
$ErrorActionPreference = 'Stop'
$AppId = 'ReadyRoom.Hub'
$Root = Split-Path -Parent $PSScriptRoot
$Py = $Python
if (-not $Py) {
    $conda = Join-Path $env:USERPROFILE 'miniconda3\envs\hub\pythonw.exe'
    if (Test-Path $conda) { $Py = $conda }
    else { $Py = Join-Path (Split-Path (Get-Command python).Source) 'pythonw.exe' }
}
$Programs = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
$Lnk = Join-Path $Programs 'Ready Room.lnk'

$s = (New-Object -ComObject WScript.Shell).CreateShortcut($Lnk)
$s.TargetPath = $Py
$s.Arguments = '"' + (Join-Path $Root 'hub\hub.py') + '" --window'
$s.WorkingDirectory = $Root
$s.IconLocation = (Join-Path $Root 'hub\ready-room-perch.ico') + ',0'
$s.Description = 'Ready Room: where agent sessions queue test runs and talk'
$s.Save()

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

[StructLayout(LayoutKind.Sequential, Pack = 4)]
public struct RR_PROPERTYKEY { public Guid fmtid; public uint pid; }

[StructLayout(LayoutKind.Sequential)]
public struct RR_PROPVARIANT { public ushort vt; public ushort r1, r2, r3; public IntPtr p; public IntPtr p2; }

[ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface RR_IPropertyStore {
    void GetCount(out uint c);
    void GetAt(uint i, out RR_PROPERTYKEY k);
    void GetValue(ref RR_PROPERTYKEY k, out RR_PROPVARIANT v);
    void SetValue(ref RR_PROPERTYKEY k, ref RR_PROPVARIANT v);
    void Commit();
}

[ComImport, Guid("00021401-0000-0000-C000-000000000046")]
public class RR_CShellLink {}

public static class RR_AppId {
    public static string Set(string lnk, string appId) {
        object link = new RR_CShellLink();
        ((IPersistFile)link).Load(lnk, 2);
        RR_IPropertyStore store = (RR_IPropertyStore)link;
        RR_PROPERTYKEY key = new RR_PROPERTYKEY { fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };
        RR_PROPVARIANT v = new RR_PROPVARIANT { vt = 31, p = Marshal.StringToCoTaskMemUni(appId) };
        store.SetValue(ref key, ref v);
        store.Commit();
        Marshal.FreeCoTaskMem(v.p);
        ((IPersistFile)link).Save(lnk, true);
        RR_PROPVARIANT back;
        store.GetValue(ref key, out back);
        return back.vt == 31 ? Marshal.PtrToStringUni(back.p) : "(vt " + back.vt + ")";
    }
}
'@
"shortcut: $Lnk"
"app id:   " + [RR_AppId]::Set($Lnk, $AppId)
