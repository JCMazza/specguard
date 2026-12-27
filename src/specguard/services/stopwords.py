"""Stopwords: words that say nothing about where code lives, in an idea or in a file."""

# English function words, contractions typed without their apostrophe, and dev words so
# generic that every module has them. `change` is not one: in "plan changes" it is the subject,
# and `change_plan` is the function to find.
_STOPWORD_TEXT = """
    able about above across after again against all almost along already also although always
    among and any anyone anything are around because been before being below between beyond
    both but can cannot could currently did does doing done during each either else ever every
    everyone everything everywhere few for from get gets got had has have having her here hers
    him his how however instead into its itself just let lets like make makes making many may
    maybe might more most much must need needs never new nor not nothing now off often once
    only onto other our out over per please rather really same several she should since some
    someone something still such than that the their them themselves then there these they
    this those though through too under unless until upon use used uses using very via want wants
    was were what when where whether which while who whose why will with within without would
    yet you your arent cant couldnt didnt doesnt dont hadnt hasnt havent isnt shouldnt wasnt
    werent wont wouldnt add adds added adding set sets fix fixes fixed fixing bug bugs issue issues
    problem problems implement implements implemented implementing handle handles handled
    handling support supports supported supporting thing things stuff work works worked
    working broken correct correctly properly
    """
STOPWORDS = frozenset(_STOPWORD_TEXT.split())
