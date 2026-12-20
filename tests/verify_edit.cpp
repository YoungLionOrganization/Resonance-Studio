// Exercise the same edit transaction as Studio on a pair of aligned PCM masters.
#include "edit.h"
#include <QCoreApplication>
#include <QFile>
#include <QCryptographicHash>
#include <QFileInfo>
#include <QDir>
#include <QDebug>
#include <QJsonDocument>

static QByteArray digest(const QString &path) {
    QFile f(path);
    QCryptographicHash hash(QCryptographicHash::Sha256);
    if (!f.open(QIODevice::ReadOnly) || !hash.addData(&f)) return {};
    return hash.result().toHex();
}

int main(int argc,char **argv) {
    QCoreApplication app(argc,argv);
    auto args=app.arguments();
    if (args.size()!=4) return 2;
    const auto source=args[1], replacement=args[2];
    const QDir dir(args[3]);
    if (!dir.exists() || dir.exists("master.wav") || dir.exists("undo.wav")) return 2;
    EditProject edit;
    const auto db=dir.filePath("validation.rse");
    const auto master=dir.filePath("master.wav");
    const auto undo=dir.filePath("undo.wav");
    if (!edit.create(db,source) ||
        !edit.propose(replacement,edit.frame(42000),edit.frame(58000),edit.revision(),{{"target","mix"}}) ||
        !edit.accept() || !edit.render(master)) return 3;
    const auto accepted=digest(master);
    if (accepted.isEmpty() || accepted==digest(source) || !edit.move(-1) ||
        !edit.render(undo) || digest(undo)!=digest(source) || !edit.move(1)) return 4;
    EditProject again;
    if (!again.open(db) || !again.render(master) || digest(master)!=accepted) return 5;
    QFile::remove(undo);
    return 0;
}
