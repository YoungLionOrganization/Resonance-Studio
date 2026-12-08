#pragma once

#include <QMainWindow>
#include <QJsonObject>
#include <QJsonArray>
#include <QSettings>
#include <QHash>
#include <functional>
#include <vector>

class QDockWidget;
class QLineEdit;
class QPlainTextEdit;
class QCheckBox;
class QCloseEvent;
class QMenu;
class QAction;

class Workspace final : public QMainWindow {
public:
    Workspace();
    bool smokeTest();

protected:
    void closeEvent(QCloseEvent *event) override;

private:
    QString trKey(const QString &key) const;
    void bind(const QString &key, std::function<void(const QString &)> setter);
    void setLanguage(const QString &code);
    void setTheme(const QString &mode);
    QAction *action(const QString &key, std::function<void()> callback);
    QMenu *menu(const QString &key);
    QDockWidget *dock(const QString &key, const QString &id, QWidget *body, Qt::DockWidgetArea area);
    QWidget *parameterPage(const QString &group);
    void refreshModels();
    void chooseRepository();
    void setupEditor();
    void setupDocks();
    void setupMenus();
    void resetLayout();
    void newProject();
    void openProject();
    void saveProject();
    QJsonObject project() const;
    void applyProject(const QJsonObject &value);

    QSettings settings;
    QJsonObject dictionary;
    QJsonArray schema;
    QHash<QString, QWidget *> fields;
    std::vector<std::pair<QString, std::function<void(const QString &)>>> bindings;
    QString languageCode;
    QLineEdit *title{};
    QPlainTextEdit *caption{}, *lyrics{};
    QCheckBox *instrumental{};
    QDockWidget *libraryDock{}, *queueDock{}, *trackDock{}, *advancedDock{}, *logDock{};
};
