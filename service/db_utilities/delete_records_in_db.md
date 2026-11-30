
1. Open mongosh and select the coci database

mongosh

use coci
1. Inspect entries to get their index IDs

List the most recent entries (or filter by year/name):

// Last 10 entries
db.events_index.find().sort({ index: -1 }).limit(10)
// Or search by event name / year (e.g. ESWC 2027)
db.events_index.find({ event_name: /Semantic Web/i, year: "2027" })

1. Delete a single entry by index (replace 42 with your ID)

const id = 42;
db.events.deleteOne({ _id: id });
db.events_index.deleteOne({ index: id });

1. Delete multiple entries at once (replace [42, 43, 44] with your IDs)

const ids = [42, 43, 44];
db.events.deleteMany({ _id: { $in: ids } });
db.events_index.deleteMany({ index: { $in: ids } });

(Tip: If you want a quick one-liner straight from zsh without entering the interactive shell, run:)

mongosh coci --eval 'const ids = [42, 43]; printjson(db.events.deleteMany({ _id: { $in: ids } })); printjson(db.events_index.deleteMany({ index: { $in: ids } }));'


---
1. View Item
printjson(db.events.findOne({ _id: 42 }, { cfps: 0, "llm-output": 0 }))