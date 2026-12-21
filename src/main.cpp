#include "workspace.h"
#include "local_session.h"
#include <QApplication>
#include <QSettings>
#include <QIcon>
#include <QTemporaryDir>
#include <QTimer>
#include <cstdio>

int main(int argc, char **argv)
{
    QApplication app(argc, argv);
    app.setOrganizationName("YoungLion");
    app.setApplicationName("Resonance Studio");
    app.setApplicationVersion("0.1.0");
    app.setStyle("Fusion");
#ifdef Q_OS_LINUX
    app.setDesktopFileName("xyz.younglion.ResonanceStudio");
    app.setWindowIcon(QIcon(":/studio/studio.png"));
#endif
    const auto arguments=app.arguments();
    const bool smoke=arguments.contains("--smoke-test");
    const bool headless=arguments.contains("--headless");
    const bool allowGenerate=arguments.contains("--automation-generate");
    const bool allowControl=arguments.contains("--automation-control");
    const bool allowResults=arguments.contains("--automation-results");
    const bool automation=allowGenerate || allowControl || allowResults || arguments.contains("--automation");
    if (headless && !automation) {
        qCritical("Headless mode requires an --automation flag");
        return 2;
    }
    QString smokeCli;
#ifdef RESONANCE_CLI_SMOKE
    const auto cliArgument=arguments.indexOf("--cli-smoke-test");
    if (cliArgument>=0) {
        if (!smoke || !automation || cliArgument+1>=arguments.size()) return 2;
        smokeCli=arguments[cliArgument+1];
        if (!QFileInfo(smokeCli).isFile()) return 2;
    }
#endif
    QTemporaryDir isolated(QDir::temp().filePath("rs-XXXXXX"));
    if (smoke) {
        if (!isolated.isValid()) return 2;
        QSettings::setDefaultFormat(QSettings::IniFormat);
        QSettings::setPath(QSettings::IniFormat, QSettings::UserScope, isolated.path());
        QSettings::setPath(QSettings::IniFormat, QSettings::SystemScope, isolated.path());
    }
#ifdef RESONANCE_CLI_SMOKE
    if (!smokeCli.isEmpty() && !Workspace::prepareCliSmoke(isolated.path())) return 2;
#endif
    Workspace window;
    int exitCode;
    {
        local_session::Server session([&window,allowGenerate,allowControl,allowResults](const QString &method,const QJsonObject &params) {
            return window.sessionCommand(method,params,allowGenerate,allowControl,allowResults);
        });
        if (automation && (!smoke || !smokeCli.isEmpty())) {
            const auto where=smoke ? local_session::addressInDirectory(isolated.path()) : local_session::address();
            const auto failure=session.start(where);
            if (!failure.isEmpty()) { qCritical("Local automation: %s",qPrintable(failure)); return 2; }
        }
        if (headless) app.setQuitOnLastWindowClosed(false);
        else window.show();
        if (!smoke && !headless && !automation) QTimer::singleShot(0,&window,[&]{window.offerRuntimeSetup();});
        if (smoke) QTimer::singleShot(0,&app,[&]{
#ifdef RESONANCE_CLI_SMOKE
            const auto workerTest=arguments.indexOf("--worker-smoke-test");
            if (workerTest>=0) {
                app.exit(window.workerSmokeTest(arguments.value(workerTest+1)) ? 0 : 1);
                return;
            }
            if (!smokeCli.isEmpty()) {
                app.exit(window.cliSmokeTest(smokeCli,isolated.path(),allowGenerate,allowControl,allowResults) ? 0 : 1);
                return;
            }
#endif
            app.exit(window.smokeTest() ? 0 : 1);
        });
        exitCode=app.exec();
    }
#ifdef RESONANCE_CLI_SMOKE
    if (exitCode==0 && !smokeCli.isEmpty()) {
#ifdef Q_OS_UNIX
        if (QFileInfo::exists(local_session::addressInDirectory(isolated.path()).endpoint)) {
            std::fputs("Studio left its local socket behind\n",stderr);
            return 1;
        }
#endif
        if (!Workspace::cliSmokeNoSession(smokeCli,isolated.path())) return 1;
        std::puts("CLI session smoke passed");
    }
#endif
    return exitCode;
}
