#include "local_session.h"
#include <QEventLoop>
#include <QTemporaryDir>
#include <QUuid>
#include <QDebug>

#define CHECK(expr) do { if (!(expr)) { qCritical() << "Failed:" << #expr << __LINE__; return 1; } } while (false)

int main(int argc,char **argv)
{
    QCoreApplication app(argc,argv);
    QTemporaryDir temp;
    CHECK(temp.isValid());
#ifdef Q_OS_UNIX
    const auto endpoint=QDir(temp.path()).filePath("test.sock");
#else
    const auto endpoint="resonance-test-"+QUuid::createUuid().toString(QUuid::WithoutBraces);
#endif
    const local_session::Address where{endpoint,QDir(temp.path()).filePath("test.lock"),{}};
    int calls=0;
    local_session::Server server([&](const QString &method,const QJsonObject &params) {
        ++calls;
        if (method=="echo") return local_session::result(params);
        return local_session::error("unknown_method","Unsupported command");
    });
    CHECK(server.start(where).isEmpty());
    local_session::Server duplicate([](const QString &,const QJsonObject &){return QJsonObject{};});
    CHECK(!duplicate.start(where).isEmpty());
    const auto exchange=[&](const QByteArray &bytes) {
        QLocalSocket socket;
        QEventLoop loop;
        QByteArray data;
        QObject::connect(&socket,&QLocalSocket::readyRead,&loop,[&]{data+=socket.readAll();});
        QObject::connect(&socket,&QLocalSocket::disconnected,&loop,[&]{data+=socket.readAll();loop.quit();});
        QObject::connect(&socket,&QLocalSocket::connected,&loop,[&]{socket.write(bytes);});
        QTimer deadline;
        deadline.setSingleShot(true);
        QObject::connect(&deadline,&QTimer::timeout,&loop,&QEventLoop::quit);
        deadline.start(3000);
        socket.connectToServer(endpoint);
        loop.exec();
        return QJsonDocument::fromJson(data).object();
    };
    const auto valid=exchange("{\"version\":1,\"id\":\"test\",\"method\":\"echo\",\"params\":{\"a\":7}}\n");
    CHECK(valid.value("id").toString()=="test");
    CHECK(valid.value("result").toObject().value("a").toInt()==7 && calls==1);
    const auto code=[](const QJsonObject &response){return response.value("error").toObject().value("code").toString();};
    CHECK(code(exchange("not-json\n"))=="invalid_request");
    CHECK(code(exchange("{\"version\":2,\"id\":\"v\",\"method\":\"echo\"}\n"))=="unsupported_version");
    CHECK(code(exchange("{\"version\":1,\"id\":\"p\",\"method\":\"echo\",\"params\":[]}\n"))=="invalid_request");
    CHECK(code(exchange(QByteArray(local_session::MaxMessage+1,'x')))=="message_too_large");
    CHECK(calls==1);
    CHECK(code(exchange("{\"version\":1,\"id\":\"x\",\"method\":\"exec\"}\n"))=="unknown_method");
    CHECK(calls==2);
    return 0;
}
