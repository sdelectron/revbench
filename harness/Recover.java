// @category Revbench
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.scalar.Scalar;
import java.nio.file.*;
import java.util.*;
public class Recover extends GhidraScript {
 DecompInterface d=new DecompInterface();
 String decompile(Function f) throws Exception {
  var r=d.decompileFunction(f,20,monitor);
  if(!r.decompileCompleted())throw new Exception("export");
  return r.getDecompiledFunction().getC();
 }
 void refs(Function f,StringBuilder s){
  Set<String> constants=new LinkedHashSet<>(),strings=new LinkedHashSet<>();
  for(Instruction i:currentProgram.getListing().getInstructions(f.getBody(),true)){
   for(int k=0;k<i.getNumOperands();k++)for(Object o:i.getOpObjects(k))
    if(o instanceof Scalar)constants.add(o.toString());
   for(var ref:i.getReferencesFrom()){
    Data a=currentProgram.getListing().getDataAt(ref.getToAddress());
    if(a!=null && a.hasStringValue())strings.add(a.getValue().toString());
   }
  }
  s.append("\n").append(f.getName()).append(" scalar operands ").append(constants).append(" strings ").append(strings);
 }
 public void run()throws Exception{
  d.openProgram(currentProgram);
  try{
   for(Function f:currentProgram.getFunctionManager().getFunctions(true)){
    if(!f.getName().matches("f[0-9][0-9]"))continue;
    Path dir=Path.of(getScriptArgs()[0]);
    String lean=decompile(f);
    StringBuilder s=new StringBuilder("Ghidra signature "+f.getSignature().getPrototypeString()+"\n");
    refs(f,s);
    s.append("\nCallees: ");
    for(Function g:f.getCalledFunctions(monitor))s.append(g.getName()).append(" ");
    List<Function> callers=new ArrayList<>(f.getCallingFunctions(monitor));
    callers.sort(Comparator.comparing(Function::getName));
    for(Function g:callers){
     s.append("\nCaller ").append(g.getName()).append(" usage:\n").append(decompile(g));
     refs(g,s);
    }
    Files.writeString(dir.resolve(f.getName()+".txt"),lean);
    Files.writeString(dir.resolve(f.getName()+".extra"),s.toString());
   }
  } finally{d.dispose();}
 }
}
