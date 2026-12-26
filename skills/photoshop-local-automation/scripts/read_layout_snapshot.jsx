#target photoshop
(function(){
 if(!app.documents.length)throw Error('No open document');
 var d=app.activeDocument,output={path:d.fullName.fsName,width:d.width.as('px'),height:d.height.as('px'),dpi:d.resolution,saved:d.saved,texts:[]};
 function units(a){var r=[];for(var i=0;i<a.length;i++)r.push(a[i].as('px'));return r;}
 function protectedRanges(l){
  var ref=new ActionReference();ref.putProperty(stringIDToTypeID('property'),stringIDToTypeID('textKey'));ref.putIdentifier(stringIDToTypeID('layer'),l.id);
  var text=executeActionGet(ref).getObjectValue(stringIDToTypeID('textKey')),list=text.getList(stringIDToTypeID('textStyleRange')),r=[];
  for(var j=0;j<list.count;j++){var item=list.getObjectValue(j),style=item.getObjectValue(stringIDToTypeID('textStyle')),key=stringIDToTypeID('noBreak');if(style.hasKey(key)&&style.getBoolean(key))r.push([item.getInteger(stringIDToTypeID('from')),item.getInteger(stringIDToTypeID('to'))]);}return r;
 }
 function scan(p,prefix,parentsVisible){
  for(var i=0;i<p.layers.length;i++){
   var l=p.layers[i],path=prefix.concat([l.name]),shown=parentsVisible && l.visible;
   if(l.typename==='LayerSet'){
    scan(l,path,shown);
   }else if(l.kind===LayerKind.TEXT){
    var t=l.textItem,paragraph=t.kind===TextType.PARAGRAPHTEXT;
    output.texts.push({
     path:path,layerId:l.id,visible:l.visible,effectiveVisible:shown,
     contents:t.contents,kind:String(t.kind),font:t.font,sizePt:t.size.as('pt'),
     fauxBold:t.fauxBold,fauxItalic:t.fauxItalic,
     autoLeading:t.useAutoLeading,leadingPt:t.useAutoLeading?null:t.leading.as('pt'),
     position:units(t.position),bounds:units(l.bounds),
     box:paragraph?[t.width.as('px'),t.height.as('px')]:null,
     firstLineIndentPt:paragraph?t.firstLineIndent.as('pt'):null,
     spaceBeforePt:paragraph?t.spaceBefore.as('pt'):null,
     spaceAfterPt:paragraph?t.spaceAfter.as('pt'):null,
     tracking:t.tracking,horizontalScale:t.horizontalScale,verticalScale:t.verticalScale,
     justification:String(t.justification),noBreak:paragraph?protectedRanges(l):[]
    });
   }
  }
 }
 function quote(s){return '"'+s.replace(/\\/g,'\\\\').replace(/"/g,'\\"').replace(/\r/g,'\\r').replace(/\n/g,'\\n').replace(/\t/g,'\\t')+'"';}
 function json(v){if(v===null)return 'null';if(typeof v==='string')return quote(v);if(typeof v==='number'||typeof v==='boolean')return String(v);var a=[],i;if(v instanceof Array){for(i=0;i<v.length;i++)a.push(json(v[i]));return '['+a.join(',')+']';}for(i in v)if(v.hasOwnProperty(i))a.push(quote(i)+':'+json(v[i]));return '{'+a.join(',')+'}';}
 scan(d,[],true);return json(output);
})();
