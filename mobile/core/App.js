import React, { useState } from 'react';
import { Alert, Image, Pressable, ScrollView, Share, StyleSheet, Text, TextInput, View } from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { StatusBar } from 'expo-status-bar';
import { openBrowserAsync } from 'expo-web-browser';
import { splitAmount } from './split.mjs';

const labels = {
  en: ['Open Core', 'Scan a receipt', 'Receipt history', 'Split a bill', 'Total (RON)', 'People', 'Share split', 'Enter a total and 1–99 people.', 'Try again', 'Unable to open Core.', 'Privacy', 'Account', 'Unable to share the split.'],
  ro: ['Deschide Core', 'Scanează un bon', 'Istoric bonuri', 'Împarte nota', 'Total (RON)', 'Persoane', 'Distribuie calculul', 'Introdu totalul și între 1 și 99 de persoane.', 'Încearcă din nou', 'Core nu a putut fi deschis.', 'Confidențialitate', 'Cont', 'Calculul nu a putut fi distribuit.'],
};

function Action({ title, onPress, primary = false }) {
  return <Pressable accessibilityRole="button" onPress={onPress}
    style={({ pressed }) => [s.action, primary && s.primary, pressed && s.pressed]}>
    <Text style={[s.actionText, primary && s.white]}>{title}</Text>
  </Pressable>;
}

export default function App() {
  const [lang, setLang] = useState(() => Intl.DateTimeFormat().resolvedOptions().locale.startsWith('ro') ? 'ro' : 'en');
  const [amount, setAmount] = useState('');
  const [people, setPeople] = useState('2');
  const l = labels[lang];
  const format = new Intl.NumberFormat(lang === 'ro' ? 'ro-RO' : 'en-GB', {style:'currency',currency:'RON'});
  const groups = splitAmount(amount, people);
  const result = groups?.map(g => g.people + ' × ' + format.format(g.cents / 100)).join('\n');
  async function open(path) {
    try { await openBrowserAsync('https://pruvs.io' + path); }
    catch { Alert.alert(l[8], l[9]); }
  }
  async function share() {
    try { await Share.share({message: l[3] + ' · Pruvs\n' + result}); }
    catch { Alert.alert(l[8], l[12]); }
  }
  return <SafeAreaProvider><SafeAreaView style={s.screen}>
    <StatusBar style="dark" />
    <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={s.body}>
      <View style={s.header}>
        <View style={s.brand}><Image source={require('./assets/icon.png')} style={s.icon} accessible={false}/>
          <Text accessibilityRole="header" style={s.title}>Pruvs</Text></View>
        <Action title={lang === 'ro' ? 'English' : 'Română'} onPress={() => setLang(lang === 'ro' ? 'en' : 'ro')} /></View>
      <Action primary title={l[1]} onPress={() => open('/upload')} />
      <View style={s.shortcuts}>
        <Action title={l[0]} onPress={() => open('/')} />
        <Action title={l[2]} onPress={() => open('/history')} />
      </View>
      <View style={s.card}>
        <Text accessibilityRole="header" style={s.heading}>{l[3]}</Text>
        <Text>{l[4]}</Text><TextInput accessibilityLabel={l[4]} keyboardType="decimal-pad" maxLength={11} value={amount} onChangeText={setAmount} placeholder="0,00" style={s.input}/>
        <Text>{l[5]}</Text><TextInput accessibilityLabel={l[5]} keyboardType="number-pad" maxLength={2} value={people} onChangeText={setPeople} style={s.input}/>
        {result ? <><Text accessibilityLiveRegion="polite" style={s.result}>{result}</Text>
          <Action primary title={l[6]} onPress={share}/></> : !!amount && <Text>{l[7]}</Text>}
      </View>
      <View style={s.footer}><Action title={l[11]} onPress={() => open('/account')}/>
        <Action title={l[10]} onPress={() => open('/privacy')}/></View>
    </ScrollView>
  </SafeAreaView></SafeAreaProvider>;
}
const s = StyleSheet.create({
  brand:{flexDirection:'row',alignItems:'center',gap:9},
  icon:{width:38,height:38,borderRadius:12},
  shortcuts:{flexDirection:'row',flexWrap:'wrap',gap:8,justifyContent:'center'},
  result:{fontSize:24,fontWeight:'700',fontVariant:['tabular-nums'],color:'#124DDB',paddingVertical:12},
  screen:{flex:1,backgroundColor:'#F6F8FC'}, body:{padding:22,gap:12,width:'100%',maxWidth:620,alignSelf:'center'},
  header:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',gap:8,flexWrap:'wrap',marginVertical:14},
  title:{fontSize:32,fontWeight:'700',color:'#101F40'}, heading:{fontSize:22,fontWeight:'600',color:'#101F40'},
  action:{minHeight:48,justifyContent:"center",paddingHorizontal:14,paddingVertical:13,backgroundColor:'#EAF1FF',borderRadius:12,alignItems:'center'},
  primary:{backgroundColor:'#124DDB',paddingVertical:19,borderRadius:19}, actionText:{fontWeight:'600',fontSize:16,color:'#123CAD'},white:{color:'white'},pressed:{opacity:0.78,transform:[{scale:.98}]},
  card:{padding:18,gap:10,backgroundColor:'white',borderRadius:24,marginTop:8},input:{borderWidth:1,borderColor:'#93A6C0',borderRadius:8,padding:12,fontSize:18,color:'#101F40'},
  footer:{flexDirection:'row',flexWrap:'wrap',gap:10}
});
