#include "local_session.h"
#include <QEventLoop>
#include <QTemporaryDir>
#include <QUuid>
#include <cstdio>

#define CHECK(expr) do { if (!(expr)) { std::fprintf(stderr,"Failed: %s (line %d)\n",#expr,__LINE__); return 1; } } while (false)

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
        if (method=="large") return local_session::result({{"data",QString(local_session::MaxMessage,'a')}});
        return local_session::error("unknown_method","Unsupported command");
    });
    CHECK(server.start(where).isEmpty());
    local_session::Server duplicate([](const QString &,const QJsonObject &){return QJsonObject{};});
    CHECK(!duplicate.start(where).isEmpty());
    bool dispatchedBeforeNewline=false;
    const auto exchange=[&](const QByteArray &bytes,bool fragmented=false) {
        QLocalSocket socket;
        QEventLoop loop;
        QByteArray data;
        QObject::connect(&socket,&QLocalSocket::readyRead,&loop,[&]{data+=socket.readAll();});
        QObject::connect(&socket,&QLocalSocket::disconnected,&loop,[&]{data+=socket.readAll();loop.quit();});
        QObject::connect(&socket,&QLocalSocket::connected,&loop,[&]{
            if (!fragmented) {
                socket.write(bytes);
                return;
            }
            const auto before=calls;
            socket.write(bytes.chopped(1));
            QTimer::singleShot(20,&socket,[&,before]{
                dispatchedBeforeNewline=calls!=before;
                socket.write(bytes.right(1));
            });
        });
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
    const auto prefix=QByteArray(R"({"version":1,"id":"boundary","method":"echo","params":{"data":")");
    const auto suffix=QByteArray("\"}}\n");
    const auto boundary=prefix+QByteArray(local_session::MaxMessage-prefix.size()-suffix.size(),'a')+suffix;
    const auto exact=exchange(boundary,true);
    CHECK(!dispatchedBeforeNewline && exact.value("id")=="boundary" && calls==3);
    CHECK(code(exchange(QByteArray(local_session::MaxMessage,'a')))=="message_too_large");
    CHECK(calls==3);
    const auto overflow=exchange("{\"version\":1,\"id\":\"large\",\"method\":\"large\"}\n");
    CHECK(code(overflow)=="response_too_large" && overflow.value("id")=="large" && calls==4);

    QLocalSocket idle;
    QEventLoop idleLoop;
    QObject::connect(&idle,&QLocalSocket::disconnected,&idleLoop,&QEventLoop::quit);
    idle.connectToServer(endpoint);
    CHECK(idle.waitForConnected(1000));
    idle.write("{");
    CHECK(exchange("{\"version\":1,\"id\":\"parallel\",\"method\":\"echo\"}\n").value("id")=="parallel");
    CHECK(idle.state()==QLocalSocket::ConnectedState && calls==5);
    QTimer::singleShot(6500,&idleLoop,&QEventLoop::quit);
    idleLoop.exec();
    CHECK(idle.state()==QLocalSocket::UnconnectedState && calls==5);

    QLocalSocket abandoned;
    abandoned.connectToServer(endpoint);
    CHECK(abandoned.waitForConnected(1000));
    abandoned.write("{");
    abandoned.disconnectFromServer();
    CHECK(exchange("{\"version\":1,\"id\":\"after-disconnect\",\"method\":\"echo\"}\n").value("id")=="after-disconnect");
    CHECK(calls==6);
    return 0;
}
