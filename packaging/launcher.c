/*
 * Dictum launcher.
 *
 * Embeds the Python that ships inside the app bundle, so the process macOS
 * sees (and grants Microphone and Accessibility to) is Dictum itself. This
 * binary and everything else in the bundle stay byte-identical between code
 * updates; only the Python sources chosen by boot.py change.
 *
 *   Dictum.app/Contents/MacOS/Dictum                         this file
 *   Dictum.app/Contents/Frameworks/Python3.framework         Python + libraries
 *   Dictum.app/Contents/Resources/boot.py                    picks the app code
 */

#include <Python.h>
#include <libgen.h>
#include <mach-o/dyld.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char *argv[]) {
    char exe[4096], real[4096];
    uint32_t size = sizeof(exe);
    if (_NSGetExecutablePath(exe, &size) != 0 || !realpath(exe, real)) {
        fprintf(stderr, "Dictum: cannot locate the app bundle\n");
        return 1;
    }
    char *contents = dirname(dirname(strdup(real)));     /* .../Dictum.app/Contents */

    char home[4096], boot[4096];
    snprintf(home, sizeof(home), "%s/Frameworks/Python3.framework/Versions/3.9", contents);
    snprintf(boot, sizeof(boot), "%s/Resources/boot.py", contents);

    /* Use only what is inside the bundle: no user site-packages, no
     * environment overrides, no stray .pyc files written into the app. */
    unsetenv("PYTHONPATH");
    unsetenv("PYTHONSTARTUP");
    setenv("PYTHONNOUSERSITE", "1", 1);
    setenv("PYTHONDONTWRITEBYTECODE", "1", 1);
    setenv("PYTHONIOENCODING", "utf-8", 1);
    setenv("PYTHONUNBUFFERED", "1", 1);
    setenv("LC_ALL", "en_US.UTF-8", 1);

    wchar_t *whome = Py_DecodeLocale(home, NULL);
    wchar_t *wexe = Py_DecodeLocale(real, NULL);
    if (!whome || !wexe) {
        fprintf(stderr, "Dictum: cannot decode the bundle path\n");
        return 1;
    }
    Py_SetPythonHome(whome);
    Py_SetProgramName(wexe);
    Py_Initialize();
    wchar_t *args[] = { wexe };
    PySys_SetArgvEx(1, args, 0);

    FILE *fp = fopen(boot, "r");
    if (!fp) {
        fprintf(stderr, "Dictum: missing %s\n", boot);
        Py_Finalize();
        return 1;
    }
    int rc = PyRun_SimpleFile(fp, boot);
    fclose(fp);
    Py_Finalize();
    return rc != 0 ? 1 : 0;
}
