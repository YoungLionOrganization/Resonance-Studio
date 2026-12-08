#include "workspace.h"
#include <QApplication>
#include <QSettings>
#include <QTemporaryDir>
#include <QTimer>

int main(int argc, char **argv)
{
    QApplication app(argc, argv);
    app.setOrganizationName("YoungLion");
    app.setApplicationName("Resonance Studio");
    app.setApplicationVersion("0.1.0");
    app.setStyle("Fusion");
    const bool smoke = app.arguments().contains("--smoke-test");
    QTemporaryDir isolated;
    if (smoke) {
        if (!isolated.isValid()) return 2;
        QSettings::setDefaultFormat(QSettings::IniFormat);
        QSettings::setPath(QSettings::IniFormat, QSettings::UserScope, isolated.path());
    }
    Workspace window;
    window.show();
    if (smoke) QTimer::singleShot(0, &app, [&] { app.exit(window.smokeTest() ? 0 : 1); });
    return app.exec();
}
