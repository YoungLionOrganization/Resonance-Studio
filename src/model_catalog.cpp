#include "model_catalog.h"
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QSet>
#include <QHash>
#include <QtEndian>
#include <limits>
#include <algorithm>

namespace {
const QStringList knownIds{"acestep-v15-turbo","acestep-v15-turbo-shift1","acestep-v15-turbo-shift3",
 "acestep-v15-turbo-continuous","acestep-v15-sft","acestep-v15-base",
 "acestep-v15-xl-turbo","acestep-v15-xl-sft","acestep-v15-xl-base",
 "acestep-5Hz-lm-0.6B","acestep-5Hz-lm-1.7B","acestep-5Hz-lm-4B"};
QJsonObject jsonFile(const QString &path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly)||f.size()>16*1024*1024) return {};
    return QJsonDocument::fromJson(f.readAll()).object();
}
bool readWeights(const QString &path, ModelInfo &info, QSet<QString> &names)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly)) return false;
    auto prefix=f.read(8);
    if (prefix.size()!=8) return false;
    auto size=qFromLittleEndian<quint64>(prefix.constData());
    if (!size||size>16*1024*1024||size>quint64(f.size()-8)) return false;
    QJsonParseError error;
    auto doc=QJsonDocument::fromJson(f.read(qint64(size)),&error);
    if(error.error!=QJsonParseError::NoError||!doc.isObject())return false;
    auto header=doc.object();
    QList<QPair<qint64,qint64>> ranges;
    const qint64 dataBytes=f.size()-8-qint64(size);
    for(auto it=header.begin();it!=header.end();++it){
        if(it.key()=="__metadata__")continue;
        if(names.contains(it.key()))return false;
        names.insert(it.key());
        auto obj=it.value().toObject();
        auto offsets=obj.value("data_offsets").toArray(),shape=obj.value("shape").toArray();
        auto dtype=obj.value("dtype").toString();
        if(offsets.size()!=2||!obj.value("shape").isArray()||dtype.isEmpty())return false;
        auto start=offsets[0].toInteger(-1),end=offsets[1].toInteger(-1);
        if(start<0||end<start||end>dataBytes)return false;
        quint64 count=1;
        for(const auto &dim:shape){
            auto n=dim.toInteger(-1);
            if(n<0||(n&&count>std::numeric_limits<quint64>::max()/quint64(n)))return false;
            count*=quint64(n);
        }
        static const QHash<QString,quint64> width{{"BOOL",1},{"I8",1},{"U8",1},{"F8_E4M3",1},{"F8_E5M2",1},
            {"I16",2},{"U16",2},{"F16",2},{"BF16",2},{"I32",4},{"U32",4},{"F32",4},
            {"I64",8},{"U64",8},{"F64",8}};
        const auto bytes=width.value(dtype,0);
        if(!bytes||count>std::numeric_limits<quint64>::max()/bytes||count*bytes!=quint64(end-start))return false;
        if(count>std::numeric_limits<quint64>::max()-info.elements)return false;
        info.elements+=count;++info.tensors;
        if(!info.dtypes.contains(dtype))info.dtypes.append(dtype);
        ranges.append({start,end});
    }
    std::sort(ranges.begin(),ranges.end());
    qint64 end=0;
    for(const auto &range:ranges){if(range.first!=end)return false;end=range.second;}
    if(ranges.isEmpty()||end!=dataBytes)return false;
    info.bytes+=f.size();return true;
}
}
ModelInfo modelDefaults(const QString &id)
{
    ModelInfo m;m.id=id;m.known=knownIds.contains(id);
    m.family=id.startsWith("acestep-5Hz-lm-")?"LM":"DiT";
    if(!m.known)return m;
    if(m.family=="LM"){m.nominal=id.section('-',-1);return m;}
    m.nominal=id.contains("-xl-")?"4B":"2B";
    m.turbo=id.contains("turbo");m.base=id.endsWith("-base");
    m.steps=m.turbo?8:50;m.cfg=m.turbo?1:7;
    m.shift=!m.turbo||id.endsWith("shift1")?1:3;
    return m;
}
ModelInfo inspectModel(const QString &rootPath, const QString &id)
{
    auto m=modelDefaults(id);
    if(id.isEmpty()||QFileInfo(id).fileName()!=id||id=="."||id=="..")return m;
    QDir root(rootPath);
    QDir dir(root.filePath(id));m.installed=dir.exists();
    if(m.installed){
        m.config=jsonFile(dir.filePath("config.json"));
        QSet<QString> names;bool ok=!m.config.isEmpty();
        if(QFileInfo::exists(dir.filePath("model.safetensors")))ok=ok&&readWeights(dir.filePath("model.safetensors"),m,names);
        else{
            auto map=jsonFile(dir.filePath("model.safetensors.index.json")).value("weight_map").toObject();
            QSet<QString> shards;
            for(auto it=map.begin();it!=map.end();++it){
                auto shard=it.value().toString();
                if(shard.isEmpty()||QFileInfo(shard).fileName()!=shard||shard=="."||shard=="..")ok=false;
                shards.insert(shard);
            }
            if(shards.isEmpty())ok=false;
            for(const auto &shard:shards){
                QSet<QString> local;
                if(!ok||!readWeights(dir.filePath(shard),m,local)){ok=false;break;}
                for(const auto &name:local)if(names.contains(name)||map.value(name).toString()!=shard)ok=false;
                names.unite(local);
            }
            if(names.size()!=map.size())ok=false;
        }
        m.complete=ok;
        if(!ok){m.bytes=0;m.elements=0;m.tensors=0;m.dtypes.clear();}
    }
    return m;
}
QList<ModelInfo> scanModels(const QString &rootPath)
{
    QDir root(rootPath);QStringList ids=knownIds;
    for(const auto &id:root.entryList({"acestep-v15*","acestep-5Hz-lm-*"},QDir::Dirs|QDir::NoDotAndDotDot))
        if(!ids.contains(id))ids.append(id);
    QList<ModelInfo> result;
    for(const auto &id:ids)result.append(inspectModel(rootPath,id));
    return result;
}
