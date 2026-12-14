#include "local_session.h"
#include <QCommandLineParser>
#include <QElapsedTimer>
#include <QTextStream>
#include <QUuid>
#include <QThread>
#include <cstdio>
#ifdef Q_OS_WIN
#include <fcntl.h>
#include <io.h>
#endif

int main(int argc,char **argv)
{
#ifdef Q_OS_WIN
    _setmode(_fileno(stdout), _O_BINARY);
#endif
    QCoreApplication app(argc,argv);
    app.setOrganizationName("YoungLion");
    app.setApplicationName("Resonance Studio");
#ifdef Q_OS_WIN
    // CLI invocations from MCP and CI may have no console window.
    qputenv("QT_COMMAND_LINE_PARSER_NO_GUI_MESSAGE_BOXES", "1");
#endif
    QCommandLineParser parser;
    parser.setApplicationDescription("Control an explicitly enabled local YoungLion Resonance Studio session.");
    parser.addHelpOption();
#ifdef RESONANCE_QUALIFICATION_VERSION
    app.setApplicationVersion(RESONANCE_QUALIFICATION_VERSION);
    parser.addVersionOption();
#endif
    const QCommandLineOption timeoutOption("timeout","Maximum wait/watch duration in seconds (1–86400).","seconds","1800");
    parser.addOption(timeoutOption);
#ifdef RESONANCE_CLI_SMOKE
    QCommandLineOption smokeDirectory("smoke-session-directory","Use an isolated test endpoint.","directory");
    smokeDirectory.setFlags(QCommandLineOption::HiddenFromHelp);
    parser.addOption(smokeDirectory);
#endif
    parser.addPositionalArgument("command","status | capabilities | hardware | models list|info ID | library list | queue list|pause|resume | job status|result|diagnostics|cancel|retry|wait|watch ID | generate JSON | call METHOD [JSON]");
    parser.process(app);
    const auto args=parser.positionalArguments();
    QString method;
    bool wait=false,watch=false;
    QJsonObject params;
    QTextStream err(stderr);
    if (args==QStringList{"status"}) method="status";
    else if (args==QStringList{"capabilities"}) method="capabilities";
    else if (args==QStringList{"models","list"}) method="models.list";
    else if (args==QStringList{"library","list"}) method="library.list";
    else if (args.size()==3 && args[0]=="models" && args[1]=="info") {
        method="models.info";
        params.insert("model_id",args[2]);
    }
    else if (args==QStringList{"hardware"}) method="hardware.status";
    else if (args.size()==2 && args[0]=="queue" && QStringList{"list","pause","resume"}.contains(args[1])) method="queue."+args[1];
    else if (args.size()==3 && args[0]=="job" && QStringList{"status","result","diagnostics","cancel","retry","wait","watch"}.contains(args[1])) {
        wait=args[1]=="wait";
        watch=args[1]=="watch";
        method=wait || watch ? QString("job.status") : "job."+args[1];
        params.insert("job_id",args[2]);
    } else if ((args.size()==2 && args[0]=="generate") || ((args.size()==2 || args.size()==3) && args[0]=="call")) {
        const bool generate=args[0]=="generate";
        method=generate?QString("generate"):args[1];
        if (generate || args.size()==3) {
            QJsonParseError parse{};
            const auto doc=QJsonDocument::fromJson(args[generate?1:2].toUtf8(),&parse);
            if (parse.error!=QJsonParseError::NoError || !doc.isObject()) {
                err<<"Expected a JSON object for params\n";return 2;
            }
            params=doc.object();
        }
    } else {
        err<<"Invalid command; use --help\n";return 2;
    }
    bool timeoutOk=false;
    const int timeout=parser.value(timeoutOption).toInt(&timeoutOk);
    if (!timeoutOk || timeout<1 || timeout>86400 || (parser.isSet(timeoutOption) && !wait && !watch)) {
        err<<"--timeout requires job wait/watch and an integer from 1 to 86400\n";return 2;
    }
#ifdef RESONANCE_CLI_SMOKE
    const auto where=parser.isSet(smokeDirectory) ? local_session::addressInDirectory(parser.value(smokeDirectory))
                                                  : local_session::address();
#else
    const auto where=local_session::address();
#endif
    if (!where.error.isEmpty()) { err<<where.error<<'\n';return 3; }
    QElapsedTimer deadline;
    deadline.start();
    const qint64 limit=qint64(timeout)*1000;
    const auto remaining=[&] { return (wait || watch) ? qMax(qint64(0),limit-deadline.elapsed()) : qint64(8000); };
    const auto requestOnce=[&](QJsonObject &obj)->int {
        QLocalSocket socket;
        socket.setReadBufferSize(local_session::MaxMessage+1);
        socket.connectToServer(where.endpoint);
        if (!socket.waitForConnected(int(qMin(qint64(3000),remaining())))) {
            err<<"No reachable automation session. Start resonance-studio --automation. "<<socket.errorString()<<'\n';
            return 3;
        }
        const auto id=QUuid::createUuid().toString(QUuid::WithoutBraces);
        const QJsonObject request{{"version",local_session::Version},{"id",id},{"method",method},{"params",params}};
        const auto bytes=QJsonDocument(request).toJson(QJsonDocument::Compact)+'\n';
        if (bytes.size()>local_session::MaxMessage) { err<<"Request exceeds 64 KiB\n";return 2; }
        if (socket.write(bytes)!=bytes.size()) { err<<"Request write failed\n";return 3; }
        QElapsedTimer timer;
        timer.start();
        while (!socket.canReadLine() && timer.elapsed()<5000 && remaining()>0 && socket.bytesAvailable()<local_session::MaxMessage) {
            const auto left=qMin(qint64(5000)-timer.elapsed(),remaining());
            if (left<=0 || !socket.waitForReadyRead(int(left))) break;
        }
        const auto line=socket.readLine(local_session::MaxMessage+1);
        const auto response=QJsonDocument::fromJson(line);
        obj=response.object();
        if (line.size()>local_session::MaxMessage || !line.endsWith('\n') || !response.isObject() ||
            obj.value("id").toString()!=id || obj.value("version").toInt()!=local_session::Version ||
            (obj.value("result").isObject()==obj.value("error").isObject())) {
            err<<"Invalid or incomplete session response\n";return 3;
        }
        return obj.contains("error")?4:0;
    };
    const auto print=[&](const QJsonObject &obj) {
        const auto bytes=QJsonDocument(obj).toJson(QJsonDocument::Compact)+'\n';
        std::fwrite(bytes.constData(),1,size_t(bytes.size()),stdout);
        std::fflush(stdout);
    };
    QJsonObject previous;
    do {
        QJsonObject reply;
        const int code=requestOnce(reply);
        if (code==4) { print(reply);return code; }
        if (code!=0) {
            if ((wait || watch) && remaining()==0 && code==3) break;
            return code;
        }
        if (!wait && !watch) { print(reply);return 0; }
        const auto data=reply.value("result").toObject();
        const auto state=data.value("status").toString();
        const bool terminal=state=="completed" || state=="failed" || state=="cancelled";
        if (!terminal && state!="waiting" && state!="running") {
            err<<"Unexpected job status\n";return 3;
        }
        if ((watch && data!=previous) || (wait && terminal)) print(reply);
        if (terminal) return state=="completed"?0:5;
        previous=data;
        if (remaining()>0) QThread::msleep(static_cast<unsigned long>(qMin(qint64(500),remaining())));
    } while (remaining()>0);
    err<<"Job wait timed out; the job was not cancelled\n";
    return 6;
}
