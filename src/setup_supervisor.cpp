// Windows-only, shell-free process-tree supervisor for explicit setup actions.
// A suspended child is assigned to a kill-on-close Job before it can spawn.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <string>
#include <cstdio>
#include <vector>

static std::wstring quote(const wchar_t *value)
{
    std::wstring out=L"\"";
    unsigned slashes=0;
    for (const wchar_t *p=value; *p; ++p) {
        if (*p==L'\\') { ++slashes; continue; }
        if (*p==L'"') { out.append(slashes*2+1,L'\\'); out+=L'"'; }
        else { out.append(slashes,L'\\'); out+=*p; }
        slashes=0;
    }
    out.append(slashes*2,L'\\');
    out+=L'"';
    return out;
}
static int failure(const char *message)
{
    std::fprintf(stderr,"Setup supervisor: %s (Windows error %lu)\n",message,
                 static_cast<unsigned long>(GetLastError()));
    return 126;
}
int wmain(int argc,wchar_t **argv)
{
    if (argc<2) return 2;
    HANDLE job=CreateJobObjectW(nullptr,nullptr);
    if (!job) return failure("cannot create process job");
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION limits{};
    limits.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
    if (!SetInformationJobObject(job,JobObjectExtendedLimitInformation,&limits,sizeof(limits))) {
        const auto code=failure("cannot configure process job"); CloseHandle(job); return code;
    }
    std::wstring command;
    for (int i=1;i<argc;++i) { if (i>1) command+=L' '; command+=quote(argv[i]); }
    STARTUPINFOW startup{};
    startup.cb=sizeof(startup);
    startup.dwFlags=STARTF_USESTDHANDLES;
    startup.hStdInput=GetStdHandle(STD_INPUT_HANDLE);
    startup.hStdOutput=GetStdHandle(STD_OUTPUT_HANDLE);
    startup.hStdError=GetStdHandle(STD_ERROR_HANDLE);
    PROCESS_INFORMATION child{};
    if (!CreateProcessW(argv[1],command.data(),nullptr,nullptr,TRUE,
                        CREATE_SUSPENDED|CREATE_NO_WINDOW,nullptr,nullptr,&startup,&child)) {
        const auto code=failure("cannot start setup process"); CloseHandle(job); return code;
    }
    if (!AssignProcessToJobObject(job,child.hProcess) || ResumeThread(child.hThread)==DWORD(-1)) {
        const auto code=failure("cannot contain setup process");
        TerminateProcess(child.hProcess,126);
        CloseHandle(child.hThread); CloseHandle(child.hProcess); CloseHandle(job); return code;
    }
    CloseHandle(child.hThread);
    DWORD code=126;
    if (WaitForSingleObject(child.hProcess,INFINITE)==WAIT_OBJECT_0)
        GetExitCodeProcess(child.hProcess,&code);
    CloseHandle(child.hProcess);
    // Also terminate any remaining descendants on a normal parent exit.
    CloseHandle(job);
    return static_cast<int>(code);
}
